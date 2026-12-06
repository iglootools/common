from pathlib import Path

from iglootools.github import prune
from iglootools.github.client import GitHubError, GitHubErrorKind
from iglootools.github.output import (
    format_pruned_done,
    format_pruned_problems,
    format_read_error,
    format_worktree_prune_done,
    format_worktree_prune_problems,
)
from iglootools.project import ProjectError, ProjectErrorKind


def test_a_github_refusal_reads_as_githubs_message() -> None:
    error = GitHubError(GitHubErrorKind.REQUEST_FAILED, "GET /x: 403 Forbidden", 403)
    assert format_read_error(error) == "GET /x: 403 Forbidden"


def test_a_wrong_setting_names_it() -> None:
    error = ProjectError(
        ProjectErrorKind.INVALID_SETTING,
        Path("pyproject.toml"),
        "github",
    )
    assert format_read_error(error) == (
        "pyproject.toml: github in [tool.iglootools] has the wrong type"
    )


def _merged(name: str) -> prune.Decision:
    branch = prune.Branch(
        name,
        on_remote=True,
        local=True,
        protected=False,
        pull=prune.PullState.MERGED,
        pull_number=7,
    )
    return prune.decide(branch, "main")


def test_a_pruned_branch_says_where_it_went_and_why() -> None:
    pruned = prune.Pruned(_merged("feat/x"), remote=True, local=True)
    assert format_pruned_done(pruned, dry_run=False) == [
        "deleted feat/x on GitHub (#7 merged)",
        "deleted the local feat/x (#7 merged)",
    ]
    assert format_pruned_problems(pruned) == []


def test_a_kept_local_branch_is_a_problem() -> None:
    pruned = prune.Pruned(
        _merged("feat/x"),
        remote=True,
        local=False,
        kept=prune.LocalKeep(prune.LocalKeepKind.CHECKED_OUT),
    )
    assert format_pruned_done(pruned, dry_run=True) == [
        "would delete feat/x on GitHub (#7 merged)",
    ]
    assert format_pruned_problems(pruned) == [
        "kept the local feat/x: it is checked out",
    ]


def test_a_worktree_prune_says_what_it_removed_and_what_git_refused() -> None:
    worktree = prune.AgentWorktree(
        Path(".claude/worktrees/a"),
        "worktree-a",
        locked=False,
        changed=False,
        ahead=0,
    )
    decision = prune.decide_worktree(worktree, "main")
    failure = prune.WorktreeRemovalFailure(Path(".claude/worktrees/b"), "modified")
    pruned = prune.WorktreePrune([decision], removed=[decision], failures=[failure])
    assert format_worktree_prune_done(pruned, dry_run=False) == [
        "removed the worktree .claude/worktrees/a (nothing main lacks)",
    ]
    assert format_worktree_prune_problems(pruned) == [
        "kept the worktree .claude/worktrees/b: modified",
    ]
