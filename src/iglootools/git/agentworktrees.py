"""
Remove the worktrees Claude Code's agents leave behind.

Each agent run with worktree isolation gets one under `.claude/worktrees/`, on a
`worktree-<name>` branch that never reaches GitHub, and Claude Code removes it only
when the agent changed nothing. Such a worktree goes once origin's default branch holds
every commit it has and nothing in it is uncommitted.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum, auto
from pathlib import Path

from iglootools.git import local
from iglootools.git.local import count_ahead
from iglootools.process import Run, capture

CLAUDE_WORKTREES = Path(".claude", "worktrees")
"""Where Claude Code puts the worktrees it creates, under the main checkout."""


@dataclass(frozen=True)
class AgentWorktree:
    """
    A worktree Claude Code made under .claude/worktrees/, and what it holds.

    *path* is relative to the main checkout, and *branch* empty for a detached HEAD.
    """

    path: Path
    branch: str
    locked: bool
    changed: bool
    """Whether it has uncommitted changes or untracked files."""
    ahead: int
    """Commits its HEAD has that origin's default branch lacks."""


class WorktreeReason(StrEnum):
    """Why prune removes an agent's worktree, or keeps it."""

    LOCKED = auto()
    UNCOMMITTED = auto()
    UNMERGED = auto()
    MERGED = auto()


@dataclass(frozen=True)
class WorktreeDecision:
    """
    Whether prune removes an agent's worktree, and why.

    The reason's fields are the worktree's own (the commits it is ahead) and
    *default_branch*, which those commits are counted against.
    """

    worktree: AgentWorktree
    remove: bool
    reason: WorktreeReason
    default_branch: str


def decide_worktree(worktree: AgentWorktree, default_branch: str) -> WorktreeDecision:
    """
    Decide whether to remove *worktree*, and why.

    Claude Code locks an agent's worktree while the agent runs, so a locked one is
    kept: the agent may still be working in it.
    """
    match worktree:
        case AgentWorktree(locked=True):
            remove, reason = False, WorktreeReason.LOCKED
        case AgentWorktree(changed=True):
            remove, reason = False, WorktreeReason.UNCOMMITTED
        case AgentWorktree(ahead=ahead) if ahead:
            remove, reason = False, WorktreeReason.UNMERGED
        case _:
            remove, reason = True, WorktreeReason.MERGED
    return WorktreeDecision(
        worktree,
        remove=remove,
        reason=reason,
        default_branch=default_branch,
    )


def gather_worktrees(
    root: Path,
    default_branch: str,
    *,
    run: Run = capture,
) -> list[AgentWorktree]:
    """
    Return each worktree under the main checkout's .claude/worktrees/, but *root*'s own.

    *root* is any worktree of the repository. A worktree whose directory is gone is
    left out: `git worktree prune` is what forgets it. Raises GitStepError when git
    cannot say what a worktree holds.
    """
    entries = _worktree_entries(root, run=run)
    main = _worktree_path(entries[0])
    here = Path(local.git(root, "rev-parse", "--show-toplevel", run=run).strip())
    return [
        _agent_worktree(main, lines, default_branch, run=run)
        for lines in entries[1:]
        if _worktree_path(lines).is_relative_to(main / CLAUDE_WORKTREES)
        and _worktree_path(lines) != here.resolve()
        and not any(line.startswith("prunable") for line in lines)
    ]


def _worktree_entries(root: Path, *, run: Run) -> list[list[str]]:
    """Return `git worktree list --porcelain`'s entries as lines, the main one first."""
    listed = local.git(root, "worktree", "list", "--porcelain", run=run)
    return [lines for lines in map(str.splitlines, listed.split("\n\n")) if lines]


def _worktree_path(lines: list[str]) -> Path:
    return Path(lines[0].removeprefix("worktree ")).resolve()


def _agent_worktree(
    main: Path,
    lines: list[str],
    default_branch: str,
    *,
    run: Run,
) -> AgentWorktree:
    path = _worktree_path(lines)
    head = next(
        line.removeprefix("HEAD ") for line in lines if line.startswith("HEAD ")
    )
    return AgentWorktree(
        path=path.relative_to(main),
        branch=next(
            (
                line.removeprefix("branch refs/heads/")
                for line in lines
                if line.startswith("branch ")
            ),
            "",
        ),
        locked=any(line.startswith("locked") for line in lines),
        changed=bool(local.git(path, "status", "--porcelain", run=run).strip()),
        ahead=count_ahead(main, default_branch, head, run=run),
    )


@dataclass(frozen=True)
class WorktreeRemovalFailure:
    """A worktree `git worktree remove` refused, at *path*, with git's *stderr*."""

    path: Path
    stderr: str


@dataclass(frozen=True)
class WorktreePrune:
    """
    What pruning the agents' worktrees decided, and what came of it.

    *removed* holds the decisions carried out, or in a plan not yet carried out, those
    it would carry out; *failures* the worktrees git refused to remove.
    """

    decisions: list[WorktreeDecision]
    removed: list[WorktreeDecision]
    failures: list[WorktreeRemovalFailure]


def plan_worktree_prune(decisions: Sequence[WorktreeDecision]) -> WorktreePrune:
    """Return the plan that removes each of *decisions*' worktrees it lets go."""
    return WorktreePrune(
        list(decisions),
        removed=[decision for decision in decisions if decision.remove],
        failures=[],
    )


def remove_worktrees(
    root: Path,
    planned: WorktreePrune,
    *,
    run: Run = capture,
) -> WorktreePrune:
    """
    Remove each worktree *planned* lets go, from the checkout *root*; return what came.

    Run it before deleting branches: git deletes no branch a worktree has checked out.
    First forgets the worktrees whose directory is gone. Removes with plain
    `git worktree remove`, which refuses a worktree whose files changed since it was
    checked: that is a failure of the result. Raises GitStepError when git cannot list
    or forget them.
    """
    local.git(root, "worktree", "prune", run=run)
    main = _worktree_path(_worktree_entries(root, run=run)[0])
    removed = [
        (decision, _remove_worktree(main, decision, run=run))
        for decision in planned.removed
    ]
    return replace(
        planned,
        removed=[decision for decision, failure in removed if failure is None],
        failures=[failure for _, failure in removed if failure is not None],
    )


def _remove_worktree(
    main: Path,
    decision: WorktreeDecision,
    *,
    run: Run,
) -> WorktreeRemovalFailure | None:
    path = decision.worktree.path
    result = run(["git", "worktree", "remove", str(main / path)], main)
    if result.returncode != 0:
        return WorktreeRemovalFailure(path, result.stderr.strip())
    return None
