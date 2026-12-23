from dataclasses import replace
from pathlib import Path

from iglootools.adoption import adopt, output as adoption_output
from iglootools.adoption.adopt import Outcome, OutcomeKind, Result
from iglootools.adoption.adopt_all import ProblemKind, ProjectProblem, SkipKind, Skipped
from iglootools.adoption.callers import AdditionKind
from iglootools.common import output, release
from iglootools.github import merge
from iglootools.github.client import GitHubError, GitHubErrorKind
from iglootools.github.worktree import FastForward, FastForwardAction
from iglootools.parallel import CancelledError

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


def test_a_failure_in_a_kept_worktree_says_where_it_is() -> None:
    error = adopt.KeptWorktreeError(
        Path("/work/w"),
        GitHubError(GitHubErrorKind.REQUEST_FAILED, "push failed"),
    )
    assert adoption_output.format_adopt_failure(error) == (
        "push failed The worktree is kept at /work/w."
    )


def test_a_tag_mismatch_names_both_tags() -> None:
    error = release.TagMismatchError("v1.33.0", "iglootools--v1.33.0")
    worded = output.format_release_failure(error)
    assert "v1.33.0" in worded
    assert "iglootools--v1.33.0" in worded


def test_an_interruption_says_to_run_again() -> None:
    outcome = Outcome(Result.REFUSED, OutcomeKind.INTERRUPTED, error=CancelledError())
    assert (
        adoption_output.format_adopt_outcome(outcome)
        == "interrupted; run again to resume"
    )


def test_a_merged_adopt_says_what_became_of_the_default_branch() -> None:
    outcome = Outcome(
        Result.MERGED,
        OutcomeKind.MERGE_ENDED,
        9,
        merge=merge.Outcome(merge.OutcomeKind.MERGED, PULL),
        base="main",
        fast_forward=FastForward(FastForwardAction.UP_TO_DATE),
    )
    assert (
        adoption_output.format_adopt_outcome(outcome)
        == "merged; main already up to date"
    )


def test_a_closed_pull_request_says_how_to_go_on() -> None:
    outcome = Outcome(
        Result.REFUSED,
        OutcomeKind.CLOSED_UNMERGED,
        9,
        branch="chore/iglootools-1.33.1",
    )
    assert adoption_output.format_adopt_outcome(outcome) == (
        "#9 was closed without merging; reopen it or delete chore/iglootools-1.33.1"
    )


def test_a_moved_file_counts_its_pins_and_renamed_commands() -> None:
    event = adopt.FileChanged(Path("mise.toml"), 1, 2)
    assert adoption_output.format_adopt_event(event) == (
        "Changed 1 pin(s) and 2 renamed command(s) in mise.toml"
    )


def test_a_fast_forward_event_reads_as_a_sentence() -> None:
    event = adopt.FastForwarded("main", FastForward(FastForwardAction.MERGE))
    assert adoption_output.format_adopt_event(event) == "Fast-forwarded main"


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


def test_the_dry_run_of_a_resumed_release_lists_only_what_is_left() -> None:
    found = release.Plan(
        release.PlanKind.RESUME_AFTER_PLUGIN_TAG,
        "1.33.0",
        "1.33.0",
        (release.Stage.PLAIN_TAG,),
    )
    assert output.format_release_steps(found) == [
        "Resuming: iglootools--v1.33.0 exists.",
        (
            "Would tag iglootools--v1.33.0's commit v1.33.0, push it, "
            "and check both tags name it."
        ),
        "Would fast-forward the checkout's default branch, where that is safe.",
    ]


def test_a_version_not_newer_names_the_current_one() -> None:
    found = release.Plan(release.PlanKind.NOT_NEWER, "1.31.9", "1.32.2")
    assert output.format_release_plan(found) == (
        "1.31.9 is not newer than the current 1.32.2"
    )


def _change(workplace: adopt.Workplace) -> adopt.Preview:
    return adopt.Preview(
        adopt.PreviewKind.CHANGE,
        "1.33.1",
        "chore/iglootools-1.33.1",
        merge_it=True,
        update_plugin=False,
        workplace=workplace,
        moves=(adopt.FileAdded(Path("mise.toml"), AdditionKind.MISE_TASKS),),
        locks=True,
    )


def test_the_adopt_dry_run_says_each_step_in_order() -> None:
    assert adoption_output.format_adopt_preview(_change(adopt.IN_WORKTREE)) == [
        (
            "Would create chore/iglootools-1.33.1 from the default branch, up to "
            "date, in a temporary worktree."
        ),
        "Would add the release's mise tasks for the checks in mise.toml",
        "Would regenerate uv.lock.",
        "Would commit what still differs, and push: chore: move to iglootools 1.33.1.",
        "Would remove the worktree.",
        "Would open a pull request into the default branch.",
        "Would merge it once every check has passed, then delete the branch.",
        "Would fast-forward the checkout's default branch, where that is safe.",
    ]


def test_the_adopt_dry_run_says_where_the_work_is_kept_and_left() -> None:
    workplace = adopt.Workplace(keep_worktree=True, skip_fast_forward=True)
    lines = adoption_output.format_adopt_preview(_change(workplace))
    assert "Would remove the worktree, or keep it if a step fails." in lines
    assert not [line for line in lines if "fast-forward" in line]


def test_the_adopt_dry_run_of_a_merged_release_offers_only_the_plugin() -> None:
    found = replace(
        _change(adopt.IN_WORKTREE),
        kind=adopt.PreviewKind.ALREADY_MERGED,
        pull_number=9,
        update_plugin=True,
    )
    assert adoption_output.format_adopt_preview(found) == [
        "Already merged in #9: nothing to do.",
        "Would update the Claude Code plugin installed for the project.",
    ]


def test_an_unreachable_origin_says_how_to_reach_it_without_a_prompt() -> None:
    problem = ProjectProblem(
        ProblemKind.ORIGIN_UNREACHABLE,
        "Permission denied (publickey).\nfatal: Could not read from remote.",
    )
    assert adoption_output.format_project_problem(problem) == (
        "cannot reach origin without a prompt (Permission denied (publickey).); "
        "load your key with `ssh-add`, or log in to git over HTTPS"
    )


def test_a_project_left_out_by_only_names_the_option() -> None:
    skipped = Skipped("photree", SkipKind.NOT_SELECTED)
    assert adoption_output.format_skipped(skipped) == "not in --only"
