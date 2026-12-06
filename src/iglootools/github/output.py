"""
The wording of the github group's results, for the CLI modules to print.

Only CLI code imports this module: the core returns kinds and fields, and these
functions turn them into the unindented text a user reads.
"""

import tomllib

from iglootools.github.client import GitHubError
from iglootools.github.prune import (
    Decision,
    DecisionReason,
    LocalKeep,
    LocalKeepKind,
    Pruned,
    WorktreeDecision,
    WorktreePrune,
    WorktreeReason,
)
from iglootools.github.settings import ReadError
from iglootools.project import ProjectError, ProjectErrorKind


def format_read_error(error: ReadError) -> str:
    """Return why a repository's settings, or the organization's, could not be read."""
    match error:
        case GitHubError():
            return error.detail
        case ProjectError():
            return _format_project_error(error)
        case tomllib.TOMLDecodeError():
            return f"pyproject.toml is not valid TOML: {error}"


def _format_project_error(error: ProjectError) -> str:
    match error.kind:
        case ProjectErrorKind.NO_PYPROJECT:
            return f"{error.path} not found"
        case ProjectErrorKind.NO_PROJECT_NAME:
            return f"{error.path} has no [project] name"
        case ProjectErrorKind.INVALID_SETTING:
            return (
                f"{error.path}: {error.setting} in [tool.iglootools] has the wrong type"
            )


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
