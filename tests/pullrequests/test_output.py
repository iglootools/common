import pytest

from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests import prune, pulls, ship
from iglootools.pullrequests.checks import Check
from iglootools.pullrequests.events import Opened
from iglootools.pullrequests.merge import Outcome, OutcomeKind, Preview
from iglootools.pullrequests.output import (
    format_event,
    format_log_hints,
    format_merge_outcome,
    format_merge_preview,
    format_pruned_done,
    format_pruned_problems,
    format_ship_preview,
    format_ship_refusal,
    format_watch_outcome,
)
from iglootools.pullrequests.pulls import PullRequest
from iglootools.pullrequests.verdict import Action, Verdict, VerdictKind
from iglootools.pullrequests.watch import Look, Waiting
from iglootools.services.github.client import Repository
from iglootools.tools.git.commitlint import Commit


def _merged(name: str) -> prune.Decision:
    branch = prune.Branch(
        name,
        on_remote=True,
        local=True,
        protected=False,
        pull=pulls.PullState.MERGED,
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


@pytest.mark.parametrize(
    ("verdict", "said"),
    [
        (
            Verdict(Action.DONE, VerdictKind.CHECKS_PASSED),
            "every check passed (head abc1234)",
        ),
        (
            Verdict(Action.REFUSE, VerdictKind.CHECKS_FAILED, ("lint",)),
            "failed: lint (head abc1234)",
        ),
        (
            Verdict(Action.WAIT, VerdictKind.CHECKS_PENDING, ("lint",)),
            "timed out, waiting for lint",
        ),
    ],
)
def test_a_watch_says_how_it_ended(verdict: Verdict, said: str) -> None:
    assert format_watch_outcome(Look(_PULL, (), verdict)) == said


def test_only_a_check_github_actions_ran_has_a_log_to_read() -> None:
    checks = [
        Check("ci/legacy", done=True, failed=True),
        Check("lint", done=True, failed=True, job=42),
    ]
    assert format_log_hints(checks, Repository("iglootools", "common")) == [
        (
            "Run 'gh run view --job 42 --log-failed --repo iglootools/common' to see"
            " why lint failed."
        ),
    ]


def test_a_stale_head_names_the_pushed_commit_short() -> None:
    verdict = Verdict(Action.WAIT, VerdictKind.STALE_HEAD, head="def4567890")
    assert format_event(Waiting(7, verdict)) == (
        "waiting for GitHub to report the pushed head def4567"
    )


def test_a_resumed_pull_request_reads_as_resuming() -> None:
    event = Opened(Repository("iglootools", "nbkp"), 3, resumed=True)
    assert format_event(event) == "Resuming iglootools/nbkp#3"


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
