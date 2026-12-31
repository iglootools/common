from dataclasses import replace
from pathlib import Path

from iglootools.adoption import (
    adopt,
    events,
    outcome as adoption_outcome,
    output as adoption_output,
    preview,
)
from iglootools.adoption.adopt_all import ProblemKind, ProjectProblem, SkipKind, Skipped
from iglootools.adoption.callers import AdditionKind
from iglootools.adoption.outcome import Outcome, OutcomeKind, Result
from iglootools.foundation.parallel import CancelledError
from iglootools.foundation.versions import CommitSha, parse_version
from iglootools.project.locks import Lock
from iglootools.pullrequests import merge, pulls
from iglootools.services.github.client import GitHubError, GitHubErrorKind
from iglootools.standards.setup.findings import SetupRule
from iglootools.tools.git.worktree import FastForward, FastForwardAction

PULL = pulls.PullRequest(
    number=9,
    state="closed",
    merged=True,
    draft=False,
    mergeable_state="clean",
    head_sha=CommitSha("abc1234"),
    head_ref="chore/iglootools-1.33.1",
    head_repository="iglootools/nbkp",
    base_ref="main",
    base_repository="iglootools/nbkp",
)


def test_a_failure_in_a_kept_worktree_says_where_it_is() -> None:
    error = adoption_outcome.KeptWorktreeError(
        Path("/work/w"),
        GitHubError(GitHubErrorKind.REQUEST_FAILED, "push failed"),
    )
    assert adoption_output.format_adopt_failure(error) == (
        "push failed The worktree is kept at /work/w."
    )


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
    event = events.FileChanged(Path("mise.toml"), 1, 2)
    assert adoption_output.format_adopt_event(event) == (
        "Changed 1 pin(s) and 2 old name(s) in mise.toml"
    )


def test_a_corrected_file_names_the_rules_it_is_corrected_for() -> None:
    event = events.FileFixed(Path(".gitignore"), (SetupRule.GITIGNORE_ENTRY,))
    assert adoption_output.format_adopt_event(event) == (
        "Corrected gitignore-entry in .gitignore"
    )


def test_a_fast_forward_event_reads_as_a_sentence() -> None:
    event = events.FastForwarded("main", FastForward(FastForwardAction.MERGE))
    assert adoption_output.format_adopt_event(event) == "Fast-forwarded main"


def _change(workplace: adopt.Workplace) -> preview.Preview:
    return preview.Preview(
        preview.PreviewKind.CHANGE,
        parse_version("1.33.1"),
        "chore/iglootools-1.33.1",
        merge_it=True,
        update_plugin=False,
        workplace=workplace,
        moves=(
            events.FileFixed(Path(".gitignore"), (SetupRule.GITIGNORE_ENTRY,)),
            events.FileFixed(Path("dprint.jsonc"), ()),
            events.ConfigMoved(Path("old.yaml"), Path("new.yaml")),
            events.FileAdded(Path("demo.yml"), AdditionKind.GENERATED_WORKFLOW),
        ),
        locks=(Lock.UV,),
        finishing=("gen",),
    )


def test_the_adopt_dry_run_says_each_step_in_order() -> None:
    assert adoption_output.format_adopt_preview(_change(adopt.IN_WORKTREE)) == [
        (
            "Would create chore/iglootools-1.33.1 from the default branch, up to "
            "date, in a temporary worktree."
        ),
        "Would correct gitignore-entry in .gitignore",
        "Would correct what the other corrections need in dprint.jsonc",
        "Would move old.yaml to new.yaml",
        "Would add the workflow the release generates in demo.yml",
        "Would regenerate uv.lock.",
        "Would run iglootools repo checks gen.",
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
        kind=preview.PreviewKind.ALREADY_MERGED,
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


def test_a_moved_config_and_a_lock_read_as_sentences() -> None:
    moved = events.ConfigMoved(Path("old.yaml"), Path("new.yaml"))
    assert adoption_output.format_adopt_event(moved) == "Moved old.yaml to new.yaml"
    assert adoption_output.format_adopt_event(events.Locking(Lock.MISE)) == (
        "Updating mise.lock"
    )


def test_a_finishing_family_s_progress_and_failure_read_as_sentences() -> None:
    assert adoption_output.format_adopt_event(events.Finishing("gen")) == (
        "Running iglootools repo checks gen"
    )
    assert adoption_output.format_adopt_event(
        events.FinishingFailed("gen", "no uv"),
    ) == ("iglootools repo checks gen failed, going on without it: no uv")
