"""Word what the git steps did, or why one failed, for the CLI modules to print."""

from iglootools.tools.git.agentworktrees import (
    WorktreeDecision,
    WorktreePrune,
    WorktreeReason,
)
from iglootools.tools.git.local import GitStepError, GitStepFailureKind
from iglootools.tools.git.worktree import FastForward, FastForwardAction


def format_git_step_error(error: GitStepError) -> str:
    """Return what a failed git step did, or why it stopped."""
    match error.kind:
        case GitStepFailureKind.COMMAND_FAILED:
            return f"{' '.join(error.command)}: {error.output}"
        case GitStepFailureKind.SWITCHED_BRANCH:
            return (
                f"the checkout left {error.branch} for"
                f" {error.current or 'a detached HEAD'} before the commit, so nothing"
                " was committed or pushed; the changes meant for"
                f" {error.branch} are uncommitted there"
            )


def format_worktree_reason(decision: WorktreeDecision) -> str:
    """Return, in a few words, why prune removes an agent's worktree or keeps it."""
    match decision.reason:
        case WorktreeReason.LOCKED:
            return "locked, so an agent may still be using it"
        case WorktreeReason.UNCOMMITTED:
            return "uncommitted changes"
        case WorktreeReason.UNMERGED:
            return (
                f"{decision.worktree.ahead} commit(s) {decision.default_branch} lacks"
            )
        case WorktreeReason.MERGED:
            return f"nothing {decision.default_branch} lacks"


def format_worktree_prune_done(pruned: WorktreePrune, *, dry_run: bool) -> list[str]:
    """Return the agents' worktrees pruning removed, or would remove, and why."""
    verb = "would remove" if dry_run else "removed"
    return [
        f"{verb} the worktree {decision.worktree.path}"
        f" ({format_worktree_reason(decision)})"
        for decision in pruned.removed
    ]


def format_worktree_prune_problems(pruned: WorktreePrune) -> list[str]:
    """Return the agents' worktrees git refused to remove, with what it said."""
    return [
        f"kept the worktree {failure.path}: {failure.stderr}"
        for failure in pruned.failures
    ]


def format_fast_forward(base: str, result: FastForward | GitStepError) -> str:
    """Return what fast-forwarding *base* after a merge did, as a clause."""
    if isinstance(result, GitStepError):
        return f"{base} not fast-forwarded: {format_git_step_error(result)}"
    match result.action:
        case FastForwardAction.UP_TO_DATE:
            return f"{base} already up to date"
        case FastForwardAction.MOVE_REF | FastForwardAction.MERGE:
            return f"fast-forwarded {base}"
        case FastForwardAction.DIVERGED:
            return f"{base} left alone: it has commits GitHub lacks"
        case FastForwardAction.HAS_CHANGES:
            return f"{base} left alone: {result.checkout} has changes"
