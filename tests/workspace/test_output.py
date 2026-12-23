from pathlib import Path

from iglootools.claude import output as claude_output
from iglootools.claude.plugin import PluginError, PluginFailureKind
from iglootools.claude.plugins import PluginSyncProblem, PluginSyncProblemKind
from iglootools.dependencies.updates import Update
from iglootools.github import prune
from iglootools.github.client import Repository
from iglootools.workspace import output
from iglootools.workspace.clone import CloneFailure, CloneFailureKind
from iglootools.workspace.run import RunReason, RunReasonKind
from iglootools.workspace.sync import (
    MISE_STEPS,
    OtherWorktree,
    SyncProblem,
    SyncProblemKind,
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


def _opened(name: str) -> prune.Decision:
    branch = prune.Branch(
        name,
        on_remote=True,
        local=True,
        protected=False,
        pull=prune.PullState.OPEN,
        pull_number=8,
    )
    return prune.decide(branch, "main")


class TestFormatSyncWarning:
    def test_a_switch_from_unmerged_work_says_the_branch_is_kept(self) -> None:
        warning = SyncWarning(
            SyncWarningKind.SWITCHED_FROM_UNMERGED,
            "feat/y",
            base="main",
            decision=_opened("feat/y"),
        )
        assert output.format_sync_warning(warning, dry_run=False) == (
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
        assert output.format_sync_warning(warning, dry_run=True) == (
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
        assert output.format_sync_warning(warning, dry_run=False) == (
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
        assert output.format_sync_warning(warning, dry_run=False).endswith(
            "'git stash branch <new-branch>' brings them back on a new branch",
        )


def test_uncommitted_changes_off_the_default_branch_suggest_forcing() -> None:
    problem = SyncProblem(
        SyncProblemKind.UNCOMMITTED_CHANGES,
        branch="feat/y",
        base="main",
    )
    assert output.format_sync_failure(problem) == (
        "has uncommitted changes on feat/y; left as it is; --force stashes them and "
        "switches to main"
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
    assert claude_output.format_plugin_sync_problem(problem) == (
        "marketplace x not added: no reason given"
    )


def test_a_failed_claude_command_names_it_and_what_it_said() -> None:
    error = PluginError(
        PluginFailureKind.COMMAND_FAILED,
        command=["claude", "plugin", "list", "--json"],
        output="not logged in",
    )
    assert claude_output.format_plugin_error(error) == (
        "claude plugin list --json failed: not logged in"
    )


def test_settings_that_are_not_an_object_name_the_file() -> None:
    error = PluginError(
        PluginFailureKind.INVALID_SETTINGS,
        path=Path(".claude/settings.json"),
    )
    assert claude_output.format_plugin_error(error) == (
        ".claude/settings.json: not a JSON object"
    )


class TestFormatUpdates:
    UPDATES = tuple(Update(f"package{n}", "1.0", "2.0", "minor") for n in range(6))

    def test_updates_within_the_limit_take_a_line_each(self) -> None:
        assert output.format_updates(self.UPDATES[:5], limit=5) == [
            f"package{n} 1.0 → 2.0 (minor)" for n in range(5)
        ]

    def test_updates_past_the_limit_end_with_how_many_are_left_out(self) -> None:
        assert output.format_updates(self.UPDATES, limit=5) == [
            *(f"package{n} 1.0 → 2.0 (minor)" for n in range(4)),
            "… and 2 more",
        ]

    def test_an_update_without_a_size_leaves_it_out(self) -> None:
        assert output.format_update(Update("tar", "7.5.23", "7.5.24")) == (
            "tar 7.5.23 → 7.5.24"
        )
