"""The worktrees a checkout's repository has besides the checkout itself."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.git import agentworktrees
from iglootools.tools.git.worktreelist import Worktree, list_worktrees


@dataclass(frozen=True)
class OtherWorktree:
    """
    A worktree of the checkout's repository other than the checkout itself.

    *path* is relative to the checkout when inside it, as an agent's is; *branch* is
    empty for a detached HEAD; *kept* is why prune kept it, when it decided.
    """

    path: Path
    branch: str
    locked: bool
    kept: agentworktrees.WorktreeDecision | None = None


def reasons_kept(
    decisions: list[agentworktrees.WorktreeDecision],
) -> dict[Path, agentworktrees.WorktreeDecision]:
    """Return why prune keeps each agent worktree it keeps, by the worktree's path."""
    return {
        decision.worktree.path: decision
        for decision in decisions
        if not decision.remove
    }


def other_worktrees(
    path: Path,
    *,
    kept_because: Mapping[Path, agentworktrees.WorktreeDecision] | None = None,
    run: Run = capture,
) -> list[OtherWorktree]:
    """
    Return each worktree of *path*'s repository other than *path* itself.

    A worktree inside the checkout, as an agent's under `.claude/worktrees/` is, has
    its path relative to it, and carries why prune kept it when *kept_because*, keyed
    by that relative path, says.
    """
    here = path.resolve()
    reasons = kept_because or {}
    return [
        _other_worktree(found, here, reasons)
        for found in list_worktrees(path, run=run)
        if found.path.resolve() != here
    ]


def _other_worktree(
    found: Worktree,
    here: Path,
    reasons: Mapping[Path, agentworktrees.WorktreeDecision],
) -> OtherWorktree:
    where = found.path.resolve()
    shown = where.relative_to(here) if where.is_relative_to(here) else where
    return OtherWorktree(
        shown,
        found.branch,
        locked=found.locked,
        kept=reasons.get(shown),
    )
