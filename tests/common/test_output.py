from pathlib import Path

from iglootools.common import adopt, output, release
from iglootools.common.adopt import Outcome, OutcomeKind, Result
from iglootools.github import merge
from iglootools.github.client import GitHubError, GitHubErrorKind
from iglootools.github.worktree import FastForward, FastForwardAction
from iglootools.workspace.parallel import CancelledError

PULL = merge.PullRequest(
    number=9,
    state="closed",
    merged=True,
    draft=False,
    mergeable_state="clean",
    head_sha="abc1234",
    head_ref="chore/iglootools-1.33.1",
    head_repository="iglootools/nbkp",
    base_ref="main",
    base_repository="iglootools/nbkp",
)


def test_a_failure_is_followed_by_the_notes_its_error_carries() -> None:
    error = GitHubError(GitHubErrorKind.REQUEST_FAILED, "push failed")
    error.add_note("The worktree is kept at /tmp/w.")
    assert output.format_adopt_failure(error) == (
        "push failed The worktree is kept at /tmp/w."
    )


def test_an_interruption_says_to_run_again() -> None:
    outcome = Outcome(Result.REFUSED, OutcomeKind.INTERRUPTED, error=CancelledError())
    assert output.format_adopt_outcome(outcome) == "interrupted; run again to resume"


def test_a_merged_adopt_says_what_became_of_the_default_branch() -> None:
    outcome = Outcome(
        Result.MERGED,
        OutcomeKind.MERGE_ENDED,
        9,
        merge=merge.Outcome(merge.OutcomeKind.MERGED, PULL),
        base="main",
        fast_forward=FastForward(FastForwardAction.UP_TO_DATE),
    )
    assert output.format_adopt_outcome(outcome) == "merged; main already up to date"


def test_a_closed_pull_request_says_how_to_go_on() -> None:
    outcome = Outcome(
        Result.REFUSED,
        OutcomeKind.CLOSED_UNMERGED,
        9,
        branch="chore/iglootools-1.33.1",
    )
    assert output.format_adopt_outcome(outcome) == (
        "#9 was closed without merging; reopen it or delete chore/iglootools-1.33.1"
    )


def test_a_moved_file_counts_its_pins_and_renamed_commands() -> None:
    event = adopt.FileChanged(Path("mise.toml"), 1, 2)
    assert output.format_adopt_event(event) == (
        "Changed 1 pin(s) and 2 renamed command(s) in mise.toml"
    )


def test_a_fast_forward_event_reads_as_a_sentence() -> None:
    event = adopt.FastForwarded("main", FastForward(FastForwardAction.MERGE))
    assert output.format_adopt_event(event) == "Fast-forwarded main"


def test_a_completed_release_says_what_became_of_the_default_branch() -> None:
    outcome = release.Outcome(
        12,
        released=True,
        base="main",
        fast_forward=FastForward(FastForwardAction.MOVE_REF),
    )
    assert output.format_release_outcome(outcome, "1.33.0") == (
        "released 1.33.0; fast-forwarded main"
    )
