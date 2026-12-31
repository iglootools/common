"""Word what the checkout commands did: the sentences the core leaves out."""

import shlex

from iglootools.checkouts.otherworktrees import OtherWorktree
from iglootools.checkouts.prune import (
    Decision,
    DecisionReason,
    LocalKeep,
    LocalKeepKind,
    Pruned,
)
from iglootools.checkouts.setup import (
    SetupFailure,
    SetupProblem,
    SetupStep,
    SetupStepKind,
)
from iglootools.checkouts.status import StatusProblem
from iglootools.checkouts.sync.model import (
    SyncFailure,
    SyncProblem,
    SyncProblemKind,
    SyncResult,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)
from iglootools.checkouts.toolchain import ToolchainError, ToolchainErrorKind
from iglootools.foundation.versions import Version
from iglootools.repo.clone import CloneFailure
from iglootools.repo.output import format_clone_failure
from iglootools.services.github.client import GitHubError
from iglootools.tools.git.local import GitStepError
from iglootools.tools.git.output import (
    format_git_step_error,
    format_worktree_prune_done,
    format_worktree_prune_problems,
    format_worktree_reason,
)

DETACHED = "a detached HEAD"


def format_status_problem(problem: StatusProblem) -> str:
    """Return what kept a repository's status from being read whole."""
    match problem:
        case GitHubError():
            return problem.detail
        case GitStepError():
            return format_git_step_error(problem)
        case CloneFailure():
            return format_clone_failure(problem)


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
        case SyncWarningKind.COMMON_OUTDATED:
            return (
                f"pins iglootools/common {_tag(warning.pinned)}, older than"
                f" {_tag(warning.newest)}; pass --adopt-common to move it"
            )
        case SyncWarningKind.COMMON_PINS_WRONG:
            return (
                "its pins on iglootools/common have problems;"
                " 'iglootools repo pins lint' lists them"
            )


def _tag(version: Version | None) -> str:
    return "" if version is None else version.tag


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


def format_decision_reason(decision: Decision) -> str:
    """Return, in a few words, why prune deletes a branch or keeps it."""
    branch, default_branch = decision.branch, decision.default_branch
    match decision.reason:
        case DecisionReason.DEFAULT_BRANCH:
            return "default branch"
        case DecisionReason.PROTECTED:
            return "protected"
        case DecisionReason.PUSHED_AFTER_MERGE:
            return f"{branch.ahead} commit(s) pushed after #{branch.pull_number} merged"
        case DecisionReason.MERGED:
            return f"#{branch.pull_number} merged"
        case DecisionReason.OPEN:
            return f"#{branch.pull_number} open"
        case DecisionReason.CLOSED:
            return f"#{branch.pull_number} closed without merging"
        case DecisionReason.UNMERGED_AGENT_WORK:
            return f"{branch.local_ahead} commit(s) {default_branch} lacks"
        case DecisionReason.MERGED_AGENT_WORK:
            return f"Claude Code's, nothing {default_branch} lacks"
        case DecisionReason.NO_PULL:
            return "no pull request"


def format_pruned_done(pruned: Pruned, *, dry_run: bool) -> list[str]:
    """Return what deleting a merged branch did, or would do, where and why."""
    name = pruned.decision.branch.name
    verb = "would delete" if dry_run else "deleted"
    reason = format_decision_reason(pruned.decision)
    return [
        *([f"{verb} {name} on GitHub ({reason})"] if pruned.remote else []),
        *([f"{verb} the local {name} ({reason})"] if pruned.local else []),
    ]


def format_pruned_problems(pruned: Pruned) -> list[str]:
    """Return why deleting a merged branch kept its local copy, if it did."""
    name = pruned.decision.branch.name
    return (
        []
        if pruned.kept is None
        else [f"kept the local {name}: {_format_local_keep(pruned.kept)}"]
    )


def _format_local_keep(kept: LocalKeep) -> str:
    match kept.kind:
        case LocalKeepKind.CHECKED_OUT:
            return "it is checked out"
        case LocalKeepKind.REFUSED:
            return kept.stderr


def format_kept_branch(decision: Decision) -> str:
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
