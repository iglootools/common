from pathlib import Path

from iglootools.common.plugin import PluginError, PluginFailureKind
from iglootools.github import prune
from iglootools.github.client import Repository
from iglootools.workspace import output
from iglootools.workspace.clone import CloneFailure, CloneFailureKind
from iglootools.workspace.plugins import PluginSyncProblem, PluginSyncProblemKind
from iglootools.workspace.run import RunReason, RunReasonKind
from iglootools.workspace.sync import (
    MISE_STEPS,
    OtherWorktree,
    SyncResult,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)


def _merged(name: str) -> prune.Decision:
    branch = prune.Branch(
        name,
        on_remote=True,
        local=False,
        protected=False,
        pull=prune.PullState.MERGED,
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
        assert output.format_sync_done(result, dry_run=False) == [
            "switched from a detached HEAD to main",
            "deleted feat/x on GitHub (#7 merged)",
            "ran mise install and mise deps install",
        ]

    def test_a_dry_run_says_what_it_would_do(self) -> None:
        step = SyncStep(SyncStepKind.FAST_FORWARDED, branch="main")
        assert output.format_sync_step(step, dry_run=True) == "would fast-forward main"


def test_a_branch_left_unmerged_suggests_forcing_the_switch() -> None:
    warning = SyncWarning(SyncWarningKind.LEFT_UNMERGED, "feat/y", base="main")
    assert output.format_sync_warning(warning) == (
        "left on feat/y (no branch), which has not merged; --force switches it to main"
    )


def test_another_worktree_shows_its_branch_and_lock() -> None:
    found = OtherWorktree(Path(".claude/worktrees/a"), "", locked=True)
    assert output.format_other_worktree(found) == (
        "worktree .claude/worktrees/a on a detached HEAD (locked)"
    )


def test_an_origin_elsewhere_names_both_repositories() -> None:
    failure = CloneFailure(
        CloneFailureKind.OTHER_ORIGIN,
        origin=Repository("someone", "nbkp"),
        expected=Repository("iglootools", "nbkp"),
    )
    assert output.format_clone_failure(failure) == (
        "its origin is someone/nbkp, not iglootools/nbkp"
    )


def test_a_missing_task_is_named() -> None:
    reason = RunReason(RunReasonKind.NO_SUCH_TASK, task="lint")
    assert output.format_run_reason(reason) == "has no task 'lint'"


def test_a_marketplace_that_failed_without_output_says_so() -> None:
    problem = PluginSyncProblem(PluginSyncProblemKind.MARKETPLACE_NOT_ADDED, "x")
    assert output.format_plugin_sync_problem(problem) == (
        "marketplace x not added: no reason given"
    )


def test_a_failed_claude_command_names_it_and_what_it_said() -> None:
    error = PluginError(
        PluginFailureKind.COMMAND_FAILED,
        command=["claude", "plugin", "list", "--json"],
        output="not logged in",
    )
    assert output.format_plugin_error(error) == (
        "claude plugin list --json failed: not logged in"
    )


def test_settings_that_are_not_an_object_name_the_file() -> None:
    error = PluginError(
        PluginFailureKind.INVALID_SETTINGS,
        path=Path(".claude/settings.json"),
    )
    assert output.format_plugin_error(error) == (
        ".claude/settings.json: not a JSON object"
    )
