from pathlib import Path

import pytest

from iglootools.git.commitlint import Commit
from iglootools.git.local import GitStepError, GitStepFailureKind
from iglootools.git.worktree import FastForward, FastForwardAction
from iglootools.github import prune, ship
from iglootools.github.client import GitHubError, GitHubErrorKind, Repository
from iglootools.github.events import Opened
from iglootools.github.merge import (
    Action,
    Outcome,
    OutcomeKind,
    Preview,
    PullRequest,
    Verdict,
    VerdictKind,
    Waiting,
)
from iglootools.github.output import (
    format_event,
    format_fast_forward,
    format_git_step_error,
    format_merge_outcome,
    format_merge_preview,
    format_pruned_done,
    format_pruned_problems,
    format_read_error,
    format_ship_preview,
    format_ship_refusal,
    format_worktree_prune_done,
    format_worktree_prune_problems,
)
from iglootools.project import ProjectError, ProjectErrorKind
from iglootools.versions import CommitSha


def test_a_github_refusal_reads_as_githubs_message() -> None:
    error = GitHubError(GitHubErrorKind.REQUEST_FAILED, "GET /x: 403 Forbidden", 403)
    assert format_read_error(error) == "GET /x: 403 Forbidden"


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


def test_a_wrong_setting_names_it() -> None:
    error = ProjectError(
        ProjectErrorKind.INVALID_SETTING,
        Path("pyproject.toml"),
        "github",
    )
    assert format_read_error(error) == (
        "pyproject.toml: github in [tool.iglootools] has a wrong type or value"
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
    pruned = prune.Pruned(prune.Deletion(_merged("feat/x"), remote=True, local=True))
    assert format_pruned_done(pruned, dry_run=False) == [
        "deleted feat/x on GitHub (#7 merged)",
        "deleted the local feat/x (#7 merged)",
    ]
    assert format_pruned_problems(pruned) == []


def test_a_branch_git_refused_to_delete_is_kept_with_git_s_reason() -> None:
    planned = prune.Deletion(_merged("feat/x"), remote=False, local=True)
    pruned = prune.Pruned(planned, refused="error: not fully merged")
    assert pruned.deletion == planned
    assert format_pruned_done(pruned, dry_run=False) == []
    assert format_pruned_problems(pruned) == [
        "kept the local feat/x: error: not fully merged",
    ]


def test_a_kept_local_branch_is_a_problem() -> None:
    pruned = prune.Pruned(
        prune.Deletion(
            _merged("feat/x"),
            remote=True,
            local=False,
            kept=prune.LocalKeep(prune.LocalKeepKind.CHECKED_OUT),
        ),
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


_PULL = PullRequest(
    number=7,
    state="open",
    merged=False,
    draft=False,
    mergeable_state="clean",
    head_sha=CommitSha("abc1234567"),
    head_ref="docs/x",
    head_repository="iglootools/common",
    base_ref="main",
    base_repository="iglootools/common",
)


@pytest.mark.parametrize(
    ("verdict", "lines"),
    [
        (
            Verdict(Action.MERGE, VerdictKind.CHECKS_PASSED),
            [
                "Would merge #7 (head abc1234) into main with a merge commit.",
                "Would delete docs/x on GitHub, and locally if checked out.",
            ],
        ),
        (
            Verdict(Action.WAIT, VerdictKind.CHECKS_PENDING, ("preflight",)),
            [
                "Would wait: waiting for preflight.",
                (
                    "Then, if every check passes: would merge #7 (head abc1234) "
                    "into main with a merge commit."
                ),
                "Would delete docs/x on GitHub, and locally if checked out.",
            ],
        ),
        (
            Verdict(Action.REFUSE, VerdictKind.CHECKS_FAILED, ("preflight",)),
            ["Would not merge: failed: preflight."],
        ),
        (
            Verdict(Action.DONE, VerdictKind.ALREADY_MERGED),
            [
                "Already merged.",
                "Would delete docs/x on GitHub, and locally if checked out.",
            ],
        ),
    ],
)
def test_the_merge_dry_run_says_each_action_it_would_take(
    verdict: Verdict,
    lines: list[str],
) -> None:
    found = Preview(_PULL, verdict, deletes_branch=True)
    assert format_merge_preview(found) == lines


def test_a_merge_dry_run_that_keeps_the_branch_says_no_deletion() -> None:
    found = Preview(
        _PULL,
        Verdict(Action.MERGE, VerdictKind.CHECKS_PASSED),
        deletes_branch=False,
    )
    assert format_merge_preview(found) == [
        "Would merge #7 (head abc1234) into main with a merge commit.",
    ]


def test_a_timeout_says_what_it_was_still_waiting_for() -> None:
    outcome = Outcome(
        OutcomeKind.TIMED_OUT,
        _PULL,
        Verdict(Action.WAIT, VerdictKind.CHECKS_NOT_STARTED, ("preflight", "lint")),
    )
    assert format_merge_outcome(outcome) == (
        "timed out, waiting for preflight, lint to start"
    )


def test_a_stale_head_names_the_pushed_commit_short() -> None:
    verdict = Verdict(Action.WAIT, VerdictKind.STALE_HEAD, head="def4567890")
    assert format_event(Waiting(7, verdict)) == (
        "waiting for GitHub to report the pushed head def4567"
    )


def test_a_resumed_pull_request_reads_as_resuming() -> None:
    event = Opened(Repository("iglootools", "nbkp"), 3, resumed=True)
    assert format_event(event) == "Resuming iglootools/nbkp#3"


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


class TestShip:
    def test_the_dry_run_says_each_step_of_a_new_branch(self) -> None:
        planned = ship.ShipPlan(
            branch="chore/x",
            base="main",
            creates_branch=True,
            commits=(Commit(CommitSha("abc123"), "chore: x", ""),),
            title="chore: x",
            body="",
        )
        assert format_ship_preview(planned, merge_it=False) == [
            "Would move 1 commit(s) to a new chore/x.",
            "Would rebase chore/x onto origin/main, and push it.",
            "Would open a pull request, unless one is open: chore: x",
        ]

    @pytest.mark.parametrize("kind", ship.RefusalKind)
    def test_every_refusal_is_worded(self, kind: ship.RefusalKind) -> None:
        assert format_ship_refusal(ship.Refusal(kind, "main", "x", 2))
