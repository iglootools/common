import json
import threading
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import pytest
import typer

from iglootools.cliwiring.console import OutputFormat
from iglootools.pullrequests import verdict
from iglootools.pullrequests.cli import renovating
from iglootools.pullrequests.dependencies import renovate
from iglootools.pullrequests.dependencies.updates import Update
from iglootools.services.github.client import GitHub, RateLimitedError, Transport
from iglootools.services.github.cliwiring.session import rate_limit_pause
from iglootools.services.github.repositories import OrganizationRepository
from tests.conftest import UnexpectedCallError

NBKP = OrganizationRepository(
    "nbkp",
    archived=False,
    default_branch="main",
    ssh_url="",
    https_url="",
)

UV_UPDATE = """\
| Package | Update | Change |
|---|---|---|
| uv | patch | `0.9.1` → `0.9.2` |
"""


def _pull(number: int, *, mergeable_state: str = "clean") -> dict[str, object]:
    return {
        "number": number,
        "state": "open",
        "merged": False,
        "draft": False,
        "mergeable_state": mergeable_state,
        "head": {
            "sha": f"sha{number}",
            "ref": f"renovate/{number}",
            "repo": {"full_name": "iglootools/nbkp"},
        },
        "base": {"ref": "main", "repo": {"full_name": "iglootools/nbkp"}},
    }


class FakeGitHub:
    """Answers the listing and what merge.preview reads, with green checks."""

    def __init__(self, failing: frozenset[int] = frozenset()) -> None:
        self.failing = failing

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com/repos/iglootools/nbkp")
        if path.startswith("/pulls?state=open"):
            listed = [
                {
                    "number": 1,
                    "title": "update uv",
                    "body": UV_UPDATE,
                    "user": {"login": "renovate[bot]"},
                },
                {
                    "number": 2,
                    "title": "a feature",
                    "body": None,
                    "user": {"login": "someone"},
                },
                {
                    "number": 3,
                    "title": "conflicts",
                    "body": None,
                    "user": {"login": "renovate[bot]"},
                },
                {
                    "number": 4,
                    "title": "bump tar",
                    "body": "Bumps tar from 7.5.23 to 7.5.24.",
                    "user": {"login": "dependabot[bot]"},
                },
            ]
            return 200, json.dumps(listed if path.endswith("page=1") else []).encode()
        match path:
            case "/pulls/1" | "/pulls/4":
                return 200, json.dumps(_pull(int(path[-1]))).encode()
            case "/pulls/3" if 3 in self.failing:
                return 502, b'{"message": "Bad Gateway"}'
            case "/pulls/3":
                return 200, json.dumps(_pull(3, mergeable_state="dirty")).encode()
            case "/rules/branches/main":
                return 200, b"[]"
            case _ if path.endswith("/check-runs?per_page=100"):
                runs = [
                    {
                        "name": "preflight",
                        "status": "completed",
                        "conclusion": "success",
                    },
                ]
                return 200, json.dumps({"check_runs": runs}).encode()
            case _ if path.endswith("/status"):
                return 200, b'{"statuses": []}'
            case _:
                raise UnexpectedCallError((method, path))


def test_only_renovate_s_and_dependabot_s_pull_requests_are_listed_with_verdicts() -> (
    None
):
    found = renovate.find_pulls(GitHub("t", transport=FakeGitHub()), NBKP)
    assert [(pull.number, pull.verdict) for pull in found] == [
        (1, verdict.Verdict(verdict.Action.MERGE, verdict.VerdictKind.CHECKS_PASSED)),
        (
            3,
            verdict.Verdict(
                verdict.Action.REFUSE,
                verdict.VerdictKind.CONFLICTS,
                base_ref="main",
            ),
        ),
        (4, verdict.Verdict(verdict.Action.MERGE, verdict.VerdictKind.CHECKS_PASSED)),
    ]
    assert [pull.mergeable for pull in found] == [True, False, True]


def test_a_pull_request_that_cannot_be_assessed_carries_its_problem() -> None:
    github = GitHub("t", transport=FakeGitHub(failing=frozenset({3})))
    found = renovate.find_pulls(github, NBKP)
    assert (found[1].number, found[1].verdict) == (3, None)
    assert found[1].error is not None
    assert found[1].error.status == 502
    assert not found[1].mergeable


def test_each_pull_request_carries_what_its_body_says_it_updates() -> None:
    found = renovate.find_pulls(GitHub("t", transport=FakeGitHub()), NBKP)
    assert [(pull.number, pull.updates) for pull in found] == [
        (1, (Update("uv", "0.9.1", "0.9.2", "patch"),)),
        (3, ()),
        (4, (Update("tar", "7.5.23", "7.5.24"),)),
    ]


def test_the_json_is_alone_on_stdout_when_pulls_are_merged(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = GitHub("t", transport=FakeGitHub())
    stop = threading.Event()
    renovating.finish_renovate(
        github,
        renovate.find_pulls(github, NBKP),
        [],
        merge_them=True,
        dry_run=True,
        output=OutputFormat.JSON,
        file=None,
        stop=stop,
        pause=rate_limit_pause(stop),
    )
    printed = capsys.readouterr()
    assert [pull["number"] for pull in json.loads(printed.out)] == [1, 3, 4]
    assert "[dry-run] Would merge nbkp#1" in printed.err


def _limited(*_request: object) -> tuple[int, bytes]:
    raise RateLimitedError(datetime.now(UTC) + timedelta(hours=1), 403, "")


@pytest.mark.parametrize("transport", [FakeGitHub(), _limited])
def test_an_interrupted_listing_aborts_even_while_waiting_for_the_rate_limit(
    transport: Transport,
) -> None:
    stop = threading.Event()
    stop.set()
    with pytest.raises(typer.Abort):
        renovating.every_renovate_pull(
            rate_limit_pause(stop).client(GitHub("t", transport=transport)),
            [NBKP],
            stop=stop,
            on_done=lambda _name: None,
        )


@pytest.mark.parametrize("unread", [True, False])
def test_no_pull_request_is_said_only_when_every_repository_was_read(
    capsys: pytest.CaptureFixture[str],
    *,
    unread: bool,
) -> None:
    stop = threading.Event()
    limited = RateLimitedError(datetime.now(UTC), 403, "")
    read = renovating.finish_renovate(
        GitHub("t", transport=_limited),
        [],
        [renovate.Unread("nbkp", limited)] if unread else [],
        merge_them=False,
        dry_run=False,
        output=OutputFormat.HUMAN,
        file=None,
        stop=stop,
        pause=rate_limit_pause(stop),
    )
    assert read is not unread
    assert bool(capsys.readouterr().out) is not unread
