from datetime import UTC, datetime

from iglootools.pullrequests.dependencies import output as dependencies_output
from iglootools.pullrequests.dependencies.lookup import ProposedUpdate
from iglootools.pullrequests.dependencies.renovate import Unread
from iglootools.pullrequests.dependencies.updates import Update
from iglootools.services.github.client import (
    GitHubError,
    GitHubErrorKind,
    RateLimitedError,
)


class TestFormatUpdates:
    UPDATES = tuple(Update(f"package{n}", "1.0", "2.0", "minor") for n in range(6))

    def test_updates_within_the_limit_take_a_line_each(self) -> None:
        assert dependencies_output.format_updates(self.UPDATES[:5], limit=5) == [
            f"package{n} 1.0 → 2.0 (minor)" for n in range(5)
        ]

    def test_updates_past_the_limit_end_with_how_many_are_left_out(self) -> None:
        assert dependencies_output.format_updates(self.UPDATES, limit=5) == [
            *(f"package{n} 1.0 → 2.0 (minor)" for n in range(4)),
            "… and 2 more",
        ]

    def test_an_update_without_a_size_leaves_it_out(self) -> None:
        assert dependencies_output.format_update(Update("tar", "7.5.23", "7.5.24")) == (
            "tar 7.5.23 → 7.5.24"
        )


class TestFormatProposed:
    def test_the_columns_line_up(self) -> None:
        updates = (
            ProposedUpdate("mise", "mise.toml", "uv", "0.13", ("0.14", "1.0")),
            ProposedUpdate("pep621", "pyproject.toml", "typer", "0.29.5", ("0.30",)),
        )
        assert dependencies_output.format_proposed(updates).splitlines() == [
            "mise    mise.toml       uv     0.13    0.14, 1.0",
            "pep621  pyproject.toml  typer  0.29.5  0.30",
        ]

    def test_no_update_says_so(self) -> None:
        assert dependencies_output.format_proposed(()) == "No updates."


class TestFormatUnread:
    NOW = datetime(2027, 1, 1, 14, 38, 36, tzinfo=UTC)

    def _format(self, *unread: Unread) -> list[str]:
        return dependencies_output.format_unread(unread, now=self.NOW, timezone=UTC)

    def test_a_rate_limit_takes_one_line_with_when_it_ends(self) -> None:
        limited = RateLimitedError(datetime(2027, 1, 1, 15, 2, tzinfo=UTC), 403, "")
        (line,) = self._format(Unread("nbkp#697", limited), Unread("photree", limited))
        assert "15:02 (in 24 min)" in line
        assert "nbkp#697, photree" in line

    def test_a_cause_several_share_takes_one_line(self) -> None:
        offline = GitHubError(GitHubErrorKind.UNREACHABLE, "offline")
        (line,) = self._format(Unread("nbkp", offline), Unread("photree", offline))
        assert "nbkp, photree" in line

    def test_causes_of_their_own_take_a_line_each(self) -> None:
        errors = [
            GitHubError(GitHubErrorKind.REQUEST_FAILED, f"GET /{n}: 502", 502)
            for n in range(2)
        ]
        assert self._format(
            Unread("nbkp", errors[0]),
            Unread("photree", errors[1]),
        ) == [
            "nbkp: GET /0: 502",
            "photree: GET /1: 502",
        ]
