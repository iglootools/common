from collections.abc import Mapping

import pytest

from iglootools.services.github.client import GitHubError
from iglootools.services.github.registry import is_public_image


class FakeRegistry:
    """Answers every request with *status*, and keeps what it was asked."""

    def __init__(self, status: int) -> None:
        self.status = status
        self.asked: list[tuple[str, Mapping[str, str]]] = []

    def __call__(
        self,
        _method: str,
        url: str,
        headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        self.asked.append((url, headers))
        return self.status, b""


class TestIsPublicImage:
    @pytest.mark.parametrize(
        ("status", "public"),
        [(200, True), (401, False), (403, False), (404, False)],
    )
    def test_the_registry_reply_tells(self, status: int, public: bool) -> None:  # noqa: FBT001 - a parametrized expectation
        registry = FakeRegistry(status)
        assert is_public_image("iglootools", "demo", transport=registry) is public

    def test_the_question_is_anonymous_and_in_lower_case(self) -> None:
        registry = FakeRegistry(200)
        is_public_image("IglooTools", "demo", transport=registry)
        [(url, headers)] = registry.asked
        assert url == "https://ghcr.io/token?scope=repository:iglootools/demo:pull"
        assert "Authorization" not in headers

    def test_an_answer_that_tells_nothing_is_an_error(self) -> None:
        with pytest.raises(GitHubError) as raised:
            is_public_image("iglootools", "demo", transport=FakeRegistry(503))
        assert raised.value.status == 503
