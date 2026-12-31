from pathlib import Path

import pytest

from iglootools.tools.git import agentworktrees
from iglootools.tools.git.agentworktrees import (
    AgentWorktree,
    WorktreeDecision,
    WorktreeReason,
)
from tests.conftest import commit, git


def _worktree(
    *,
    locked: bool = False,
    changed: bool = False,
    ahead: int = 0,
) -> AgentWorktree:
    return AgentWorktree(
        Path(".claude/worktrees/agent-a1"),
        "worktree-agent-a1",
        locked=locked,
        changed=changed,
        ahead=ahead,
    )


@pytest.mark.parametrize(
    ("worktree", "remove", "reason"),
    [
        (_worktree(), True, WorktreeReason.MERGED),
        (_worktree(ahead=3), False, WorktreeReason.UNMERGED),
        (_worktree(changed=True), False, WorktreeReason.UNCOMMITTED),
        (_worktree(locked=True), False, WorktreeReason.LOCKED),
    ],
)
def test_an_agent_worktree_is_removed_only_when_idle_clean_and_merged(
    worktree: AgentWorktree,
    *,
    remove: bool,
    reason: WorktreeReason,
) -> None:
    assert agentworktrees.decide_worktree(worktree, "main") == WorktreeDecision(
        worktree,
        remove=remove,
        reason=reason,
        default_branch="main",
    )


def _agent(clone: Path, name: str, *start: str) -> Path:
    """Add the worktree Claude Code would for agent *name*, ignored as projects do."""
    (clone / ".git" / "info" / "exclude").write_text(
        ".claude/worktrees/\n",
        encoding="utf-8",
    )
    path = clone / ".claude" / "worktrees" / name
    git(clone, "worktree", "add", "-q", "-b", f"worktree-{name}", str(path), *start)
    return path


def _plan_worktree_prune(root: Path) -> agentworktrees.WorktreePrune:
    return agentworktrees.plan_worktree_prune(
        [
            agentworktrees.decide_worktree(found, "main")
            for found in agentworktrees.gather_worktrees(root, "main")
        ],
    )


def _prune_worktrees(root: Path) -> agentworktrees.WorktreePrune:
    return agentworktrees.remove_worktrees(root, _plan_worktree_prune(root))


class TestPruneWorktrees:
    def test_a_merged_worktree_is_removed_and_the_others_kept(
        self,
        clone: Path,
    ) -> None:
        _agent(clone, "agent-merged")
        commit(_agent(clone, "agent-ahead"), "work")
        (_agent(clone, "agent-changed") / "wip").write_text("wip", encoding="utf-8")
        locked = _agent(clone, "agent-locked")
        git(clone, "worktree", "lock", str(locked))
        git(clone, "worktree", "add", "-q", "-b", "elsewhere", str(clone.parent / "x"))
        pruned = _prune_worktrees(clone)
        assert [str(decision.worktree.path) for decision in pruned.removed] == [
            ".claude/worktrees/agent-merged",
        ]
        assert pruned.failures == []
        assert {
            str(decision.worktree.path): decision.reason
            for decision in pruned.decisions
            if not decision.remove
        } == {
            ".claude/worktrees/agent-ahead": WorktreeReason.UNMERGED,
            ".claude/worktrees/agent-changed": WorktreeReason.UNCOMMITTED,
            ".claude/worktrees/agent-locked": WorktreeReason.LOCKED,
        }
        assert not (clone / ".claude" / "worktrees" / "agent-merged").exists()
        assert (clone.parent / "x").is_dir()

    def test_the_plan_says_what_it_would_remove_and_removes_nothing(
        self,
        clone: Path,
    ) -> None:
        path = _agent(clone, "agent-merged")
        pruned = _plan_worktree_prune(clone)
        assert [str(decision.worktree.path) for decision in pruned.removed] == [
            ".claude/worktrees/agent-merged",
        ]
        assert path.is_dir()

    def test_the_worktree_it_runs_from_is_left_alone(self, clone: Path) -> None:
        path = _agent(clone, "agent-self")
        pruned = _prune_worktrees(path)
        assert pruned.decisions == []
        assert path.is_dir()
