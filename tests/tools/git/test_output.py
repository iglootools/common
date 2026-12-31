from pathlib import Path

import pytest

from iglootools.tools.git import agentworktrees
from iglootools.tools.git.local import GitStepError, GitStepFailureKind
from iglootools.tools.git.output import (
    format_fast_forward,
    format_git_step_error,
    format_worktree_prune_done,
    format_worktree_prune_problems,
)
from iglootools.tools.git.worktree import FastForward, FastForwardAction


def test_a_failed_git_command_reads_as_the_command_and_what_git_said() -> None:
    error = GitStepError(
        GitStepFailureKind.COMMAND_FAILED,
        ["git", "push"],
        "rejected",
    )
    assert format_git_step_error(error) == "git push: rejected"


def test_a_switched_checkout_names_both_branches() -> None:
    error = GitStepError(
        GitStepFailureKind.SWITCHED_BRANCH,
        branch="chore/x",
        current="",
    )
    worded = format_git_step_error(error)
    assert "chore/x" in worded
    assert "a detached HEAD" in worded


def test_a_worktree_prune_says_what_it_removed_and_what_git_refused() -> None:
    worktree = agentworktrees.AgentWorktree(
        Path(".claude/worktrees/a"),
        "worktree-a",
        locked=False,
        changed=False,
        ahead=0,
    )
    decision = agentworktrees.decide_worktree(worktree, "main")
    failure = agentworktrees.WorktreeRemovalFailure(
        Path(".claude/worktrees/b"),
        "modified",
    )
    pruned = agentworktrees.WorktreePrune(
        [decision],
        removed=[decision],
        failures=[failure],
    )
    assert format_worktree_prune_done(pruned, dry_run=False) == [
        "removed the worktree .claude/worktrees/a (nothing main lacks)",
    ]
    assert format_worktree_prune_problems(pruned) == [
        "kept the worktree .claude/worktrees/b: modified",
    ]


@pytest.mark.parametrize(
    ("result", "said"),
    [
        (FastForward(FastForwardAction.UP_TO_DATE), "main already up to date"),
        (FastForward(FastForwardAction.MOVE_REF), "fast-forwarded main"),
        (
            FastForward(FastForwardAction.DIVERGED),
            "main left alone: it has commits GitHub lacks",
        ),
        (
            FastForward(FastForwardAction.HAS_CHANGES, Path("/w")),
            "main left alone: /w has changes",
        ),
    ],
)
def test_a_fast_forward_says_what_became_of_the_base(
    result: FastForward,
    said: str,
) -> None:
    assert format_fast_forward("main", result) == said
