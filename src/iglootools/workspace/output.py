"""
Word the workspace commands' results: the sentences the core leaves out.

The core returns kinds and fields; each function here returns the unindented text a
user reads for one of them, and the command indents and marks it.
"""

import shlex
from collections.abc import Sequence

from iglootools.common.plugin import PluginError, PluginFailureKind
from iglootools.github import prune
from iglootools.github.client import GitHubError
from iglootools.github.local import GitStepError
from iglootools.github.output import (
    format_decision_reason,
    format_git_step_error,
    format_pruned_done,
    format_pruned_problems,
    format_worktree_prune_done,
    format_worktree_prune_problems,
    format_worktree_reason,
)
from iglootools.workspace.clone import CloneFailure, CloneFailureKind
from iglootools.workspace.plugins import (
    PluginStep,
    PluginStepProblem,
    PluginStepProblemKind,
    PluginSyncProblem,
    PluginSyncProblemKind,
)
from iglootools.workspace.run import RunReason, RunReasonKind
from iglootools.workspace.status import StatusProblem
from iglootools.workspace.sync import (
    OtherWorktree,
    SyncFailure,
    SyncProblem,
    SyncProblemKind,
    SyncResult,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)
from iglootools.workspace.toolchain import (
    SetupFailure,
    SetupProblem,
    SetupStep,
    SetupStepKind,
    ToolchainError,
    ToolchainErrorKind,
)
from iglootools.workspace.updates import Update

DETACHED = "a detached HEAD"


def format_update(update: Update) -> str:
    """Return a dependency update as one line: its package, versions and size."""
    size = "" if update.update_type is None else f" ({update.update_type})"
    return f"{update.package} {update.from_version} → {update.to_version}{size}"


def format_updates(updates: Sequence[Update], *, limit: int) -> list[str]:
    """
    Return a line per update, *limit* lines at most.

    Past the limit, the last line says how many are left out, so a pull request that
    updates everything at once does not stretch the table. It never says "1 more":
    that line would take the place of the update itself.
    """
    if len(updates) <= limit:
        return [format_update(update) for update in updates]
    shown = updates[: limit - 1]
    return [
        *(format_update(update) for update in shown),
        f"… and {len(updates) - len(shown)} more",
    ]


def format_clone_failure(failure: CloneFailure) -> str:
    """Return why clone failed on a repository."""
    match failure.kind:
        case CloneFailureKind.NOT_A_CHECKOUT:
            return f"{failure.path} exists but is not a git checkout"
        case CloneFailureKind.ORIGIN_NOT_ON_GITHUB:
            detail = failure.error.detail if failure.error else ""
            return f"its origin is not a GitHub repository: {detail}"
        case CloneFailureKind.OTHER_ORIGIN:
            origin = failure.origin.slug if failure.origin else ""
            expected = failure.expected.slug if failure.expected else ""
            return f"its origin is {origin}, not {expected}"
        case CloneFailureKind.FETCH_FAILED:
            return f"git fetch failed: {failure.stderr}"
        case CloneFailureKind.CLONE_FAILED:
            return f"git clone {failure.url} failed: {failure.stderr}"


def format_run_reason(reason: RunReason) -> str:
    """Return why a task was skipped or failed in a repository."""
    match reason.kind:
        case RunReasonKind.NOT_CLONED:
            return "not cloned"
        case RunReasonKind.NO_SUCH_TASK:
            return f"has no task {reason.task!r}"
        case RunReasonKind.TASKS_UNLISTED:
            return f"mise: {reason.error}"
        case RunReasonKind.EXITED:
            return f"exited {reason.exit_status}"


def format_status_problem(problem: StatusProblem) -> str:
    """Return what kept a repository's status from being read whole."""
    match problem:
        case GitHubError():
            return problem.detail
        case GitStepError():
            return format_git_step_error(problem)
        case CloneFailure():
            return format_clone_failure(problem)


def format_setup_step(step: SetupStep, *, dry_run: bool) -> str:
    """Return what setting the workspace up did, or would do in a dry run."""
    match step.kind:
        case SetupStepKind.CREATE:
            return f"{'would create' if dry_run else 'created'} {step.name}/"
        case SetupStepKind.WRITE:
            return f"{'would write' if dry_run else 'wrote'} {step.name}"
        case SetupStepKind.INSTALL:
            verb = "would install" if dry_run else "installed"
            return f"{verb} iglootools {step.version} with uv"


def format_setup_problem(problem: SetupProblem) -> str:
    """Return what kept the workspace from being set up."""
    match problem:
        case SetupFailure():
            return f"`{' '.join(problem.command)}` failed: {problem.output}"
        case GitHubError():
            return problem.detail
        case ToolchainError():
            return _format_toolchain_error(problem)


def _format_toolchain_error(error: ToolchainError) -> str:
    match error.kind:
        case ToolchainErrorKind.NO_RELEASE:
            return "iglootools/common has no release for the workspace to use"
        case ToolchainErrorKind.NO_FILE:
            return f"iglootools/common {error.tag} has no {', '.join(error.missing)}"
        case ToolchainErrorKind.MISSING_PIN:
            return f"iglootools/common {error.tag} lacks {', '.join(error.missing)}"


def format_sync_step(step: SyncStep, *, dry_run: bool) -> str:
    """Return what sync did to a checkout, or would do in a dry run."""
    match step.kind:
        case SyncStepKind.STASHED:
            verb = "would stash" if dry_run else "stashed"
            return f"{verb} the uncommitted changes on {_on(step.branch, step.head)}"
        case SyncStepKind.SWITCHED:
            verb = "would switch" if dry_run else "switched"
            return f"{verb} from {_on(step.from_branch, step.head)} to {step.branch}"
        case SyncStepKind.FAST_FORWARDED:
            verb = "would fast-forward" if dry_run else "fast-forwarded"
            return f"{verb} {step.branch}"
        case SyncStepKind.INSTALLED:
            verb = "would run" if dry_run else "ran"
            commands = " and ".join(shlex.join(command) for command in step.commands)
            return f"{verb} {commands}"


def format_sync_warning(warning: SyncWarning, *, dry_run: bool) -> str:
    """Return what sync left alone, or did to someone's work, and how to undo it."""
    branch = warning.branch
    match warning.kind:
        case SyncWarningKind.SWITCHED_FROM_UNMERGED:
            verb = "would switch" if dry_run else "switched"
            where = _on(branch, warning.head)
            back = (
                f"{branch} is kept ({format_decision_reason(warning.decision)})"
                if branch and warning.decision
                else f"'git switch --detach {warning.head}' returns to it"
            )
            return (
                f"{verb} from {where}, which has not merged, to {warning.base}; {back}"
            )
        case SyncWarningKind.STASHED:
            verb = "would stash" if dry_run else "stashed"
            kept = bool(branch) and not (warning.decision and warning.decision.delete)
            back = (
                f"'git switch {branch} && git stash pop' brings them back"
                if kept
                else "'git stash branch <new-branch>' brings them back on a new branch"
            )
            return (
                f"{verb} the uncommitted changes on {_on(branch, warning.head)} as "
                f"'{warning.message}', the latest in 'git stash list'; {back}"
            )
        case SyncWarningKind.UNCOMMITTED_ON_MERGED:
            return f"has uncommitted changes on {branch}, which merged; kept"


def _on(branch: str, head: str) -> str:
    """Return *branch*, or the detached HEAD at *head* when there is no branch."""
    return branch or (f"{DETACHED} at {head}" if head else DETACHED)


def format_sync_failure(failure: SyncFailure) -> str:
    """Return what sync could not bring in line, or the error that stopped it."""
    match failure:
        case SyncProblem():
            return _format_sync_problem(failure)
        case GitStepError():
            return format_git_step_error(failure)
        case GitHubError():
            return failure.detail
        case CloneFailure():
            return format_clone_failure(failure)


def _format_sync_problem(problem: SyncProblem) -> str:
    branch = problem.branch
    match problem.kind:
        case SyncProblemKind.UNCOMMITTED_CHANGES:
            force = (
                f"; --force stashes them and switches to {problem.base}"
                if problem.base
                else ""
            )
            return (
                f"has uncommitted changes on {branch or DETACHED}; left as it is{force}"
            )
        case SyncProblemKind.DIVERGED:
            return f"{branch} has commits origin/{branch} lacks; left as it is"
        case SyncProblemKind.BASE_HAS_CHANGES:
            return f"{branch} not fast-forwarded: {problem.checkout} has changes"
        case SyncProblemKind.DIFFERS_FROM_ORIGIN:
            return f"{branch} still differs from origin/{branch} after the fast-forward"
        case SyncProblemKind.INSTALL_FAILED:
            return f"{shlex.join(problem.command)} failed: {problem.output}"


def format_kept_branch(decision: prune.Decision) -> str:
    """Return a branch sync kept, where it is, and why."""
    reason = format_decision_reason(decision)
    return f"kept {decision.branch.name} ({decision.branch.where}): {reason}"


def format_other_worktree(found: OtherWorktree) -> str:
    """Return another worktree of the checkout's repository, and why it was kept."""
    locked = " (locked)" if found.locked else ""
    kept = f", kept: {format_worktree_reason(found.kept)}" if found.kept else ""
    return f"worktree {found.path} on {found.branch or DETACHED}{locked}{kept}"


def format_sync_done(result: SyncResult, *, dry_run: bool) -> list[str]:
    """
    Return what sync did to a checkout, in the order it did it.

    Its own switch and fast-forward, then the worktrees and branches pruned, then the
    install, which runs last.
    """
    installs = [step for step in result.steps if step.kind == SyncStepKind.INSTALLED]
    return [
        *(
            format_sync_step(step, dry_run=dry_run)
            for step in result.steps
            if step.kind != SyncStepKind.INSTALLED
        ),
        *(
            format_worktree_prune_done(result.worktrees_pruned, dry_run=dry_run)
            if result.worktrees_pruned
            else []
        ),
        *(
            line
            for pruned in result.branches_pruned
            for line in format_pruned_done(pruned, dry_run=dry_run)
        ),
        *(format_sync_step(step, dry_run=dry_run) for step in installs),
    ]


def format_sync_problems(result: SyncResult) -> list[str]:
    """Return every problem of a checkout's sync, its pruning's included."""
    return [
        *(format_sync_failure(failure) for failure in result.problems),
        *(
            format_worktree_prune_problems(result.worktrees_pruned)
            if result.worktrees_pruned
            else []
        ),
        *(
            line
            for pruned in result.branches_pruned
            for line in format_pruned_problems(pruned)
        ),
    ]


def format_plugin_error(error: PluginError) -> str:
    """Return why a project's plugins could not be read, listed or updated."""
    command = " ".join(error.command)
    match error.kind:
        case PluginFailureKind.UNREADABLE_SETTINGS:
            return f"{error.path}: {error.output}"
        case PluginFailureKind.INVALID_SETTINGS:
            return f"{error.path}: not a JSON object"
        case PluginFailureKind.COMMAND_FAILED:
            return f"{command} failed: {_said(error.output)}"
        case PluginFailureKind.INVALID_OUTPUT:
            return f"{command} printed no JSON: {error.output}"


def format_plugin_step(step: PluginStep, *, dry_run: bool) -> str:
    """Return what a plugin of a project needed, and the version it ended on."""
    would = "would " if dry_run else ""
    version = f": {step.version}" if step.version is not None else ""
    return f"{would}{step.action} plugin {step.plugin}{version}"


def format_plugin_step_problem(
    step: PluginStep,
    problem: PluginStepProblem | PluginError,
) -> str:
    """Return why *step*'s plugin is not installed and enabled."""
    match problem:
        case PluginError():
            return format_plugin_error(problem)
        case PluginStepProblem():
            return _plugin_step_problem_kind(step, problem)


def _plugin_step_problem_kind(step: PluginStep, problem: PluginStepProblem) -> str:
    match problem.kind:
        case PluginStepProblemKind.COMMAND_FAILED:
            return f"claude plugin {step.action} failed: {_said(problem.output)}"
        case PluginStepProblemKind.NOT_LISTED:
            return (
                f"claude plugin {step.action} succeeded, but Claude Code does not list "
                "the plugin for the project"
            )
        case PluginStepProblemKind.NOT_ENABLED:
            return (
                "installed, but not enabled in the project: a "
                ".claude/settings.local.json may turn it off"
            )


def format_plugin_sync_problem(problem: PluginSyncProblem | PluginError) -> str:
    """Return what went wrong in syncing the plugins, beyond any one plugin."""
    match problem:
        case PluginError():
            return format_plugin_error(problem)
        case PluginSyncProblem():
            return _plugin_sync_problem(problem)


def _plugin_sync_problem(problem: PluginSyncProblem) -> str:
    match problem.kind:
        case PluginSyncProblemKind.NO_CLAUDE:
            return (
                "claude not found, so no plugin was synced: install Claude Code, "
                "or pass --skip-plugins"
            )
        case PluginSyncProblemKind.UNREADABLE_SETTINGS:
            detail = format_plugin_error(problem.error) if problem.error else ""
            return f"{problem.name}: {detail}"
        case PluginSyncProblemKind.UNDECLARED_MARKETPLACE:
            return (
                f"marketplace {problem.name} is not known here, and no project "
                "declares where it is"
            )
        case PluginSyncProblemKind.MARKETPLACE_NOT_ADDED:
            return f"marketplace {problem.name} not added: {_said(problem.output)}"
        case PluginSyncProblemKind.MARKETPLACE_NOT_REFRESHED:
            return f"marketplace {problem.name} not refreshed: {_said(problem.output)}"


def format_user_scoped(plugin: str) -> str:
    """Return the warning for a plugin installed at user scope, and how to remove it."""
    return (
        f"{plugin} is installed at user scope, so it loads in every session, "
        "iglootools project or not; each project installs it for itself. "
        f"Remove it: claude plugin uninstall {plugin} --scope user"
    )


def _said(output: str) -> str:
    return output or "no reason given"
