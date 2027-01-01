import json
import socket
import subprocess
import threading
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from iglootools.foundation import process
from iglootools.services.github import client
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
    GitHubErrorKind,
    RateLimitedError,
    Repository,
)


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:iglootools/common.git",
        "https://github.com/iglootools/common.git",
        "https://github.com/iglootools/common",
        "ssh://git@github.com/iglootools/common.git\n",
    ],
)
def test_remote_urls_name_the_repository(url: str) -> None:
    assert client.parse_remote(url) == Repository("iglootools", "common")


def test_a_non_github_remote_names_nothing() -> None:
    assert client.parse_remote("git@gitlab.com:someone/thing.git") is None


@pytest.mark.parametrize(
    ("slug", "expected"),
    [("a/b", Repository("a", "b")), ("a", None), ("a/b/c", None), ("/b", None)],
)
def test_slugs(slug: str, expected: Repository | None) -> None:
    assert client.parse_slug(slug) == expected


def _gh(stdout: str, returncode: int = 0) -> process.Run:
    def run(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        assert list(command) == ["gh", "auth", "token"]
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    return run


def test_the_environment_token_wins_over_gh(tmp_path: Path) -> None:
    token = client.resolve_token(
        tmp_path,
        environ={"GITHUB_TOKEN": "env"},
        run=_gh("gh"),
    )
    assert token == "env"


def test_gh_supplies_the_token_otherwise(tmp_path: Path) -> None:
    assert client.resolve_token(tmp_path, environ={}, run=_gh("gho_abc\n")) == "gho_abc"


def test_no_token_anywhere_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(GitHubError) as raised:
        client.resolve_token(tmp_path, environ={}, run=_gh("", returncode=1))
    assert raised.value.kind == GitHubErrorKind.NO_TOKEN


def test_requests_carry_the_token_and_report_errors_with_their_status() -> None:
    seen: dict[str, Mapping[str, str]] = {}

    def transport(
        _method: str,
        _url: str,
        headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        seen["headers"] = headers
        return 404, b'{"message": "Not Found"}'

    with pytest.raises(GitHubError) as raised:
        GitHub("secret", transport=transport).get("/repos/a/b")
    assert seen["headers"]["Authorization"] == "Bearer secret"
    assert raised.value.status == 404
    assert "Not Found" in raised.value.detail


NOW = datetime(2027, 1, 1, 14, 38, tzinfo=UTC)
RESET = datetime(2027, 1, 1, 15, 2, tzinfo=UTC)
USED_UP = json.dumps({"message": "API rate limit exceeded for user ID 1."}).encode()
NO_PERMISSION = b'{"message": "Upgrade to GitHub Pro"}'


@pytest.mark.parametrize(
    ("status", "headers", "body", "reset_at"),
    [
        (
            403,
            {
                "x-ratelimit-remaining": "0",
                "x-ratelimit-reset": str(int(RESET.timestamp())),
            },
            USED_UP,
            RESET,
        ),
        (429, {"retry-after": "30"}, b"", NOW + timedelta(seconds=30)),
        (403, {}, USED_UP, NOW + timedelta(minutes=1)),
        (429, {}, b"", NOW + timedelta(minutes=1)),
    ],
)
def test_a_rate_limit_says_when_it_ends(
    status: int,
    headers: Mapping[str, str],
    body: bytes,
    reset_at: datetime,
) -> None:
    limited = client.find_rate_limit(status, headers, body, now=NOW)
    assert limited is not None
    assert (limited.kind, limited.status) == (GitHubErrorKind.RATE_LIMITED, status)
    assert limited.reset_at == reset_at


@pytest.mark.parametrize(
    ("status", "headers", "body"),
    [
        (403, {"x-ratelimit-remaining": "4999"}, NO_PERMISSION),
        (404, {}, USED_UP),
        (200, {"x-ratelimit-remaining": "0"}, b"{}"),
    ],
)
def test_any_other_reply_is_no_rate_limit(
    status: int,
    headers: Mapping[str, str],
    body: bytes,
) -> None:
    assert client.find_rate_limit(status, headers, body, now=NOW) is None


@contextmanager
def _serving(reply: bytes) -> Generator[str]:
    """Answer one request on this computer with *reply*, and yield its URL."""
    with socket.create_server(("127.0.0.1", 0)) as server:

        def answer() -> None:
            connection, _ = server.accept()
            with connection:
                connection.recv(65536)
                connection.sendall(reply)

        thread = threading.Thread(target=answer)
        thread.start()
        yield f"http://127.0.0.1:{server.getsockname()[1]}/"
        thread.join()


def test_the_transport_returns_an_ordinary_refusal() -> None:
    with _serving(b"HTTP/1.0 403 Forbidden\r\n\r\n" + NO_PERMISSION) as url:
        assert client.urllib_transport("GET", url, {}, None) == (403, NO_PERMISSION)


def test_the_transport_reads_the_rate_limit_from_the_headers() -> None:
    head = (
        "HTTP/1.0 403 Forbidden\r\n"
        "X-RateLimit-Remaining: 0\r\n"
        f"X-RateLimit-Reset: {RESET.timestamp():.0f}\r\n\r\n"
    )
    with (
        _serving(head.encode() + USED_UP) as url,
        pytest.raises(RateLimitedError) as raised,
    ):
        client.urllib_transport("GET", url, {}, None)
    assert raised.value.reset_at == RESET


def test_a_refused_connection_is_a_github_error() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        closed = f"http://127.0.0.1:{server.getsockname()[1]}/"
    with pytest.raises(GitHubError) as raised:
        client.urllib_transport("GET", closed, {}, None)
    assert raised.value.kind == GitHubErrorKind.UNREACHABLE
