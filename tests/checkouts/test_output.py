from pathlib import Path

from iglootools.checkouts import output as checkouts_output
from iglootools.checkouts.otherworktrees import OtherWorktree
from iglootools.checkouts.run import RunReason, RunReasonKind
from iglootools.checkouts.sync.model import (
    MISE_STEPS,
    SyncProblem,
    SyncProblemKind,
    SyncResult,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)
from iglootools.foundation.versions import parse_version
from iglootools.pullrequests import prune, pulls
from iglootools.services.github.client import Repository
from iglootools.workspace.clone import CloneFailure, CloneFailureKind


def _merged(name: str) -> prune.Decision:
    branch = prune.Branch(
        name,
        on_remote=True,
        local=False,
        protected=False,
        pull=pulls.PullState.MERGED,
        pull_number=7,
    )
    return prune.decide(branch, "main")


class TestFormatSyncDone:
    def test_the_install_comes_after_the_pruning_as_it_runs_last(self) -> None:
        result = SyncResult(
            "nbkp",
            steps=[
                SyncStep(SyncStepKind.SWITCHED, branch="main", from_branch=""),
                SyncStep(SyncStepKind.INSTALLED, commands=MISE_STEPS),
            ],
            branches_pruned=[
                prune.Pruned(
                    prune.Deletion(_merged("feat/x"), remote=True, local=False),
                ),
            ],
        )
        assert checkouts_output.format_sync_done(result, dry_run=False) == [
            "switched from a detached HEAD to main",
            "deleted feat/x on GitHub (#7 merged)",
            "ran mise install and mise deps install",
        ]

    def test_a_dry_run_says_what_it_would_do(self) -> None:
        step = SyncStep(SyncStepKind.FAST_FORWARDED, branch="main")
        assert (
            checkouts_output.format_sync_step(step, dry_run=True)
            == "would fast-forward main"
        )


def _opened(name: str) -> prune.Decision:
    branch = prune.Branch(
        name,
        on_remote=True,
        local=True,
        protected=False,
        pull=pulls.PullState.OPEN,
        pull_number=8,
    )
    return prune.decide(branch, "main")


class TestFormatSyncWarning:
    def test_outdated_pins_name_both_releases_and_the_command(self) -> None:
        warning = SyncWarning(
            SyncWarningKind.COMMON_OUTDATED,
            pinned=parse_version("6.18.0"),
            newest=parse_version("6.19.0"),
        )
        assert checkouts_output.format_sync_warning(warning, dry_run=False) == (
            "pins iglootools/common v6.18.0, older than v6.19.0;"
            " pass --adopt-common to move it"
        )

    def test_a_switch_from_unmerged_work_says_the_branch_is_kept(self) -> None:
        warning = SyncWarning(
            SyncWarningKind.SWITCHED_FROM_UNMERGED,
            "feat/y",
            base="main",
            decision=_opened("feat/y"),
        )
        assert checkouts_output.format_sync_warning(warning, dry_run=False) == (
            "switched from feat/y, which has not merged, to main; feat/y is kept "
            "(#8 open)"
        )

    def test_a_switch_from_a_detached_head_says_how_to_return(self) -> None:
        warning = SyncWarning(
            SyncWarningKind.SWITCHED_FROM_UNMERGED,
            "",
            base="main",
            head="abc1234",
        )
        assert checkouts_output.format_sync_warning(warning, dry_run=True) == (
            "would switch from a detached HEAD at abc1234, which has not merged, to "
            "main; 'git switch --detach abc1234' returns to it"
        )

    def test_a_stash_on_a_kept_branch_pops_back_onto_it(self) -> None:
        warning = SyncWarning(
            SyncWarningKind.STASHED,
            "feat/y",
            message="iglootools sync: uncommitted changes on feat/y",
            decision=_opened("feat/y"),
        )
        assert checkouts_output.format_sync_warning(warning, dry_run=False) == (
            "stashed the uncommitted changes on feat/y as 'iglootools sync: "
            "uncommitted changes on feat/y', the latest in 'git stash list'; "
            "'git switch feat/y && git stash pop' brings them back"
        )

    def test_a_stash_on_a_deleted_branch_comes_back_on_a_new_one(self) -> None:
        warning = SyncWarning(
            SyncWarningKind.STASHED,
            "feat/x",
            message="m",
            decision=_merged("feat/x"),
        )
        assert checkouts_output.format_sync_warning(warning, dry_run=False).endswith(
            "'git stash branch <new-branch>' brings them back on a new branch",
        )


def test_uncommitted_changes_off_the_default_branch_suggest_forcing() -> None:
    problem = SyncProblem(
        SyncProblemKind.UNCOMMITTED_CHANGES,
        branch="feat/y",
        base="main",
    )
    assert checkouts_output.format_sync_failure(problem) == (
        "has uncommitted changes on feat/y; left as it is; --force stashes them and "
        "switches to main"
    )


def test_another_worktree_shows_its_branch_and_lock() -> None:
    found = OtherWorktree(Path(".claude/worktrees/a"), "", locked=True)
    assert checkouts_output.format_other_worktree(found) == (
        "worktree .claude/worktrees/a on a detached HEAD (locked)"
    )


def test_an_origin_elsewhere_names_both_repositories() -> None:
    failure = CloneFailure(
        CloneFailureKind.OTHER_ORIGIN,
        origin=Repository("someone", "nbkp"),
        expected=Repository("iglootools", "nbkp"),
    )
    assert checkouts_output.format_clone_failure(failure) == (
        "its origin is someone/nbkp, not iglootools/nbkp"
    )


def test_a_missing_task_is_named() -> None:
    reason = RunReason(RunReasonKind.NO_SUCH_TASK, subject="lint")
    assert checkouts_output.format_run_reason(reason) == "has no task 'lint'"
