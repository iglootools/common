import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import TypedDict, Unpack

import pytest

from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests import (
    checks as pullrequests_checks,
    merge,
    verdict as pullrequests_verdict,
    watch,
)
from iglootools.pullrequests.checks import Check
from iglootools.pullrequests.merge import OutcomeKind
from iglootools.pullrequests.pulls import PullRequest
from iglootools.pullrequests.verdict import Action, Verdict, VerdictKind
from iglootools.services.github.client import GitHub, RateLimitedError, Repository
from tests.conftest import UnexpectedCallError

REPO = Repository("iglootools", "common")
OPEN = PullRequest(
    number=7,
    state="open",
    merged=False,
    draft=False,
    mergeable_state="clean",
    head_sha=CommitSha("abc123"),
    head_ref="docs/x",
    head_repository="iglootools/common",
    base_ref="main",
    base_repository="iglootools/common",
)
GREEN = Check("preflight", done=True, failed=False)
RUNNING = Check("preflight", done=False, failed=False)
RED = Check("preflight", done=True, failed=True)


def _assess(
    pull: PullRequest = OPEN,
    checks: tuple[Check, ...] = (GREEN,),
    required: frozenset[str] = frozenset({"preflight"}),
    *,
    settled: bool = False,
    block_settled: bool = True,
    expected_head: CommitSha | None = None,
) -> pullrequests_verdict.Verdict:
    return pullrequests_verdict.assess(
        pull,
        checks,
        required,
        settled=settled,
        block_settled=block_settled,
        expected_head=expected_head,
    )


def test_green_checks_on_a_clean_pull_request_merge() -> None:
    assert _assess().action == Action.MERGE


def test_no_checks_reported_yet_means_wait_not_merge() -> None:
    # The bug this guards against: an empty list read as "nothing failed".
    verdict = _assess(checks=(), required=frozenset())
    assert verdict.action == Action.WAIT


def test_a_required_check_that_has_not_started_is_waited_for() -> None:
    verdict = _assess(checks=(), settled=True)
    assert verdict == Verdict(
        Action.WAIT,
        VerdictKind.CHECKS_NOT_STARTED,
        ("preflight",),
    )


@pytest.mark.parametrize("required", [frozenset({"preflight"}), frozenset[str]()])
def test_a_conflict_that_keeps_checks_from_starting_is_refused_once_settled(
    required: frozenset[str],
) -> None:
    conflicting = replace(OPEN, mergeable_state="dirty")
    assert _assess(conflicting, (), required).action == Action.WAIT
    assert _assess(conflicting, (), required, settled=True) == Verdict(
        Action.REFUSE,
        VerdictKind.CONFLICTS,
        base_ref="main",
    )


def test_a_repository_without_checks_merges_once_settled() -> None:
    assert _assess(checks=(), required=frozenset(), settled=True).action == Action.MERGE


def test_a_second_run_of_a_passed_check_is_still_waited_for() -> None:
    # Reopening a pull request starts another run of the same workflow.
    assert _assess(checks=(GREEN, RUNNING)).action == Action.WAIT


@pytest.mark.parametrize(
    ("pull", "checks", "verdict"),
    [
        (
            OPEN,
            (RED,),
            Verdict(Action.REFUSE, VerdictKind.CHECKS_FAILED, ("preflight",)),
        ),
        (
            replace(OPEN, state="closed"),
            (GREEN,),
            Verdict(Action.REFUSE, VerdictKind.CLOSED),
        ),
        (
            replace(OPEN, draft=True),
            (GREEN,),
            Verdict(Action.REFUSE, VerdictKind.DRAFT),
        ),
        (
            replace(OPEN, mergeable_state="dirty"),
            (GREEN,),
            Verdict(Action.REFUSE, VerdictKind.CONFLICTS, base_ref="main"),
        ),
        (
            replace(OPEN, mergeable_state="behind"),
            (GREEN,),
            Verdict(Action.REFUSE, VerdictKind.BEHIND, base_ref="main"),
        ),
        (
            replace(OPEN, mergeable_state="weird"),
            (GREEN,),
            Verdict(Action.REFUSE, VerdictKind.NOT_MERGEABLE, mergeable_state="weird"),
        ),
    ],
)
def test_refusals_say_why(
    pull: PullRequest,
    checks: tuple[Check, ...],
    verdict: Verdict,
) -> None:
    assert _assess(pull, checks) == verdict


def test_a_failure_is_reported_even_while_other_checks_run() -> None:
    other = Check("lint", done=False, failed=False)
    assert _assess(checks=(RED, other)).action == Action.REFUSE


def test_an_already_merged_pull_request_is_done() -> None:
    assert _assess(replace(OPEN, merged=True, state="closed")).action == Action.DONE


def test_unknown_mergeability_is_waited_for() -> None:
    assert _assess(replace(OPEN, mergeable_state="unknown")).action == Action.WAIT


def test_a_head_other_than_the_pushed_one_is_waited_for_until_settled() -> None:
    # GitHub reports a force-pushed pull request with its previous head for a moment.
    stale = _assess(checks=(RED,), expected_head=CommitSha("def456"))
    assert stale == Verdict(Action.WAIT, VerdictKind.STALE_HEAD, head="def456")


def test_once_settled_the_head_github_reports_stands() -> None:
    verdict = _assess(checks=(RED,), settled=True, expected_head=CommitSha("def456"))
    assert verdict == Verdict(
        Action.REFUSE,
        VerdictKind.CHECKS_FAILED,
        ("preflight",),
    )


def test_the_pushed_head_once_reported_is_judged_by_its_checks() -> None:
    verdict = _assess(expected_head=CommitSha("abc123"))
    assert verdict.action == Action.MERGE


def test_check_runs_and_commit_statuses_both_count() -> None:
    checks = pullrequests_checks.parse_checks(
        {
            "check_runs": [
                {"name": "preflight", "status": "completed", "conclusion": "success"},
            ],
        },
        {"statuses": [{"context": "ci/legacy", "state": "pending"}]},
    )
    assert checks == [
        Check("preflight", done=True, failed=False),
        Check("ci/legacy", done=False, failed=False),
    ]


def _workflow_run(
    suite: int,
    conclusion: str | None,
    **changes: object,
) -> dict[str, object]:
    """Return a run whose number is that of its suite, so that a later one is newer."""
    return {
        "check_suite_id": suite,
        "workflow_id": 1,
        "event": "pull_request",
        "head_branch": "docs/x",
        "run_number": suite,
        "status": "completed" if conclusion is not None else "in_progress",
        "conclusion": conclusion,
        **changes,
    }


def _job(suite: int, name: str, conclusion: str) -> dict[str, object]:
    return {
        "name": name,
        "status": "completed",
        "conclusion": conclusion,
        "check_suite": {"id": suite},
    }


# What a cancelled run leaves: the job that sums up the others has failed.
CANCELLED_JOBS = [_job(1, "build", "cancelled"), _job(1, "preflight", "failure")]
PASSED_JOBS = [_job(2, "build", "success"), _job(2, "preflight", "success")]


def _checks_of(
    jobs: list[dict[str, object]],
    *workflow_runs: dict[str, object],
) -> list[Check]:
    return pullrequests_checks.parse_checks(
        {"check_runs": jobs},
        {},
        pullrequests_checks.parse_workflow_runs({"workflow_runs": list(workflow_runs)}),
    )


def test_a_run_cancelled_for_a_newer_one_does_not_count() -> None:
    checks = _checks_of(
        CANCELLED_JOBS + PASSED_JOBS,
        _workflow_run(2, "success"),
        _workflow_run(1, "cancelled"),
    )
    assert checks == [Check("build", done=True, failed=False), GREEN]


@pytest.mark.parametrize(
    "other",
    [
        _workflow_run(2, "success", workflow_id=2),
        _workflow_run(2, "success", event="push"),
        _workflow_run(2, "success", head_branch="docs/y"),
        _workflow_run(2, "success", run_number=0),
    ],
)
def test_a_cancelled_run_that_nothing_replaced_counts(other: dict[str, object]) -> None:
    checks = _checks_of(CANCELLED_JOBS, _workflow_run(1, "cancelled"), other)
    assert [check.failed for check in checks] == [True, True]


def test_a_newer_run_does_not_excuse_a_failure() -> None:
    checks = _checks_of(
        [_job(1, "preflight", "failure"), *PASSED_JOBS],
        _workflow_run(1, "failure"),
        _workflow_run(2, "success"),
    )
    assert RED in checks


def test_the_newest_run_counts_when_it_is_cancelled_too() -> None:
    checks = _checks_of(
        [*CANCELLED_JOBS, _job(2, "preflight", "failure")],
        _workflow_run(1, "cancelled"),
        _workflow_run(2, "cancelled"),
    )
    assert checks == [RED]


def test_a_replaced_run_is_judged_once_it_has_ended() -> None:
    # Its jobs are cancelled a moment before the run itself reads as cancelled.
    checks = _checks_of(
        CANCELLED_JOBS,
        _workflow_run(1, None),
        _workflow_run(2, None),
    )
    assert checks == [Check("build", done=False, failed=False), RUNNING]


@pytest.mark.parametrize(("app", "job"), [("github-actions", 42), ("codecov", None)])
def test_only_a_check_github_actions_ran_has_a_job(app: str, job: int | None) -> None:
    run = {**RUN_FAILED, "id": 42, "app": {"slug": app}}
    checks = pullrequests_checks.parse_checks({"check_runs": [run]}, {})
    assert checks == [Check("preflight", done=True, failed=True, job=job)]


def test_required_checks_come_from_the_rulesets() -> None:
    rules = [
        {"type": "deletion"},
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [{"context": "preflight"}]},
        },
    ]
    assert pullrequests_checks.parse_required(rules) == frozenset({"preflight"})


def test_a_rate_limit_is_not_read_as_a_repository_without_rulesets() -> None:
    def limited(*_request: object) -> tuple[int, bytes]:
        raise RateLimitedError(datetime(2027, 1, 1, tzinfo=UTC), 403, "")

    with pytest.raises(RateLimitedError):
        pullrequests_checks.fetch_required(
            GitHub("token", transport=limited),
            REPO,
            "main",
        )


def _pull_json(pull: PullRequest) -> dict[str, object]:
    return {
        "number": pull.number,
        "state": pull.state,
        "merged": pull.merged,
        "draft": pull.draft,
        "mergeable_state": pull.mergeable_state,
        "head": {
            "sha": pull.head_sha,
            "ref": pull.head_ref,
            "repo": {"full_name": pull.head_repository},
        },
        "base": {"ref": pull.base_ref, "repo": {"full_name": pull.base_repository}},
    }


class FakeGitHub:
    """Answers the endpoints merge_when_green calls, from a script of check states."""

    def __init__(
        self,
        check_states: list[list[dict[str, object]]],
        rules_status: int = 200,
        merge_states: list[str] | None = None,
        *,
        draft: bool = False,
        head_repository: str = OPEN.head_repository,
        workflow_runs: list[dict[str, object]] | None = None,
    ) -> None:
        self.workflow_runs = workflow_runs or []
        self.head_repository = head_repository
        self.draft = draft
        self.check_states = check_states
        self.rules_status = rules_status
        self.merge_states = merge_states or ["clean"]
        self.merged = False
        self.calls: list[tuple[str, str, object]] = []

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com")
        self.calls.append(
            (method, path, json.loads(body) if body is not None else None),
        )
        match method, path:
            case "GET", "/repos/iglootools/common/pulls/7":
                state = (
                    self.merge_states.pop(0)
                    if len(self.merge_states) > 1
                    else self.merge_states[0]
                )
                pull = replace(
                    OPEN,
                    merged=self.merged,
                    state="closed" if self.merged else "open",
                    mergeable_state=state,
                    draft=self.draft,
                    head_repository=self.head_repository,
                )
                return 200, json.dumps(_pull_json(pull)).encode()
            case "GET", "/repos/iglootools/common/rules/branches/main":
                rules = [
                    {
                        "type": "required_status_checks",
                        "parameters": {
                            "required_status_checks": [{"context": "preflight"}],
                        },
                    },
                ]
                return self.rules_status, json.dumps(
                    rules if self.rules_status == 200 else {"message": "Upgrade"},
                ).encode()
            case (
                "GET",
                "/repos/iglootools/common/commits/abc123/check-runs?per_page=100",
            ):
                state = (
                    self.check_states.pop(0)
                    if len(self.check_states) > 1
                    else self.check_states[0]
                )
                return 200, json.dumps({"check_runs": state}).encode()
            case "GET", "/repos/iglootools/common/commits/abc123/status":
                return 200, json.dumps({"statuses": []}).encode()
            case (
                "GET",
                "/repos/iglootools/common/actions/runs?head_sha=abc123&per_page=100",
            ):
                return 200, json.dumps({"workflow_runs": self.workflow_runs}).encode()
            case "PUT", "/repos/iglootools/common/pulls/7/merge":
                self.merged = True
                return 200, b'{"merged": true}'
            case "DELETE", "/repos/iglootools/common/git/refs/heads/docs/x":
                return 204, b""
            case _:
                raise UnexpectedCallError((method, path))


class Clock:
    def __init__(self) -> None:
        self.time = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.time += seconds


RUN_PENDING: dict[str, object] = {"name": "preflight", "status": "in_progress"}
RUN_PASSED: dict[str, object] = {
    "name": "preflight",
    "status": "completed",
    "conclusion": "success",
}
RUN_FAILED: dict[str, object] = {
    "name": "preflight",
    "status": "completed",
    "conclusion": "failure",
}


class _Options(TypedDict, total=False):
    """The keyword arguments of merge_when_green a test may set."""

    timeout: float
    first_interval: float
    interval: float
    settle: float
    block_grace: float
    delete_branch: bool
    expected_head: CommitSha | None


def _run(
    fake: FakeGitHub,
    clock: Clock,
    reports: list[watch.Waiting] | None = None,
    **options: Unpack[_Options],
) -> merge.Outcome:
    reports = [] if reports is None else reports
    return merge.merge_when_green(
        GitHub("token", transport=fake),
        REPO,
        7,
        sleep=clock.sleep,
        now=clock.now,
        report=reports.append,
        **options,
    )


def test_waits_for_checks_then_merges_with_a_merge_commit_and_deletes_the_branch() -> (
    None
):
    fake, clock = FakeGitHub([[], [RUN_PENDING], [RUN_PASSED]]), Clock()
    outcome = _run(fake, clock)
    assert outcome.merged
    assert outcome.branch_deleted
    assert (
        "PUT",
        "/repos/iglootools/common/pulls/7/merge",
        {"merge_method": "merge", "sha": "abc123"},
    ) in fake.calls
    assert clock.sleeps == [30, 60]


def test_a_failed_check_is_never_merged() -> None:
    fake = FakeGitHub([[RUN_FAILED]])
    outcome = _run(fake, Clock())
    assert outcome.kind == OutcomeKind.REFUSED
    assert outcome.verdict == Verdict(
        Action.REFUSE,
        VerdictKind.CHECKS_FAILED,
        ("preflight",),
    )
    assert not [call for call in fake.calls if call[0] in ("PUT", "DELETE")]


def test_a_duplicate_run_that_was_cancelled_does_not_stop_the_merge() -> None:
    # What GitHub reported for nbkp#588: two runs of one push, the first cancelled.
    fake = FakeGitHub(
        [CANCELLED_JOBS + PASSED_JOBS],
        workflow_runs=[_workflow_run(2, "success"), _workflow_run(1, "cancelled")],
    )
    assert _run(fake, Clock()).merged


def test_workflow_runs_are_fetched_only_after_a_failure() -> None:
    fake = FakeGitHub([[RUN_PENDING], [RUN_PASSED]])
    _run(fake, Clock())
    assert not [path for _, path, _ in fake.calls if "/actions/runs" in path]


def test_an_older_head_failing_is_refused_only_after_the_settling_period() -> None:
    fake, clock = FakeGitHub([[RUN_FAILED]]), Clock()
    outcome = _run(fake, clock, settle=60, expected_head=CommitSha("def456"))
    assert outcome.verdict is not None
    assert outcome.verdict.kind == VerdictKind.CHECKS_FAILED
    assert clock.time >= 60


def test_gives_up_after_the_timeout_without_merging() -> None:
    fake = FakeGitHub([[RUN_PENDING]])
    outcome = _run(fake, Clock(), timeout=30)
    assert not outcome.merged
    assert outcome.kind == OutcomeKind.TIMED_OUT
    assert outcome.verdict == Verdict(
        Action.WAIT,
        VerdictKind.CHECKS_PENDING,
        ("preflight",),
    )


def test_each_change_in_what_it_waits_for_is_reported_once() -> None:
    fake = FakeGitHub([[], [RUN_PENDING], [RUN_PENDING], [RUN_PASSED]])
    reports: list[watch.Waiting] = []
    _run(fake, Clock(), reports)
    assert reports == [
        watch.Waiting(
            7,
            Verdict(Action.WAIT, VerdictKind.CHECKS_NOT_STARTED, ("preflight",)),
        ),
        watch.Waiting(
            7,
            Verdict(Action.WAIT, VerdictKind.CHECKS_PENDING, ("preflight",)),
        ),
    ]


def test_a_repository_without_rulesets_waits_out_the_settling_period() -> None:
    fake, clock = FakeGitHub([[]], rules_status=403), Clock()
    outcome = _run(fake, clock, settle=30)
    assert outcome.merged
    assert clock.time >= 30


def test_keep_branch_leaves_the_branch_alone() -> None:
    fake = FakeGitHub([[RUN_PASSED]])
    outcome = _run(fake, Clock(), delete_branch=False)
    assert outcome.merged
    assert not outcome.branch_deleted
    assert not [call for call in fake.calls if call[0] == "DELETE"]


def test_the_dry_run_plans_the_merge_and_the_branch_deletion() -> None:
    github = GitHub("token", transport=FakeGitHub([[RUN_PASSED]]))
    found = merge.preview(github, REPO, 7)
    assert found.verdict == Verdict(Action.MERGE, VerdictKind.CHECKS_PASSED)
    assert found.deletes_branch
    assert not merge.preview(github, REPO, 7, delete_branch=False).deletes_branch


def test_the_dry_run_of_a_fork_deletes_nothing() -> None:
    fake = FakeGitHub([[RUN_PASSED]], head_repository="someone/fork")
    assert not merge.preview(GitHub("token", transport=fake), REPO, 7).deletes_branch


def test_a_block_with_every_check_green_is_waited_on_before_it_counts() -> None:
    assert _assess(
        replace(OPEN, mergeable_state="blocked"),
        block_settled=False,
    ) == Verdict(Action.WAIT, VerdictKind.CLEARING_BLOCK)
    assert _assess(
        replace(OPEN, mergeable_state="blocked"),
        block_settled=True,
    ) == Verdict(Action.REFUSE, VerdictKind.BLOCKED)


def test_a_merge_state_that_lags_the_last_check_still_merges() -> None:
    # The race nbkp#317 hit: the required check passed, GitHub still said "blocked".
    fake = FakeGitHub([[RUN_PASSED]], merge_states=["blocked", "clean"])
    outcome = _run(fake, Clock())
    assert outcome.merged


def test_a_block_that_outlasts_the_grace_is_refused() -> None:
    fake, clock = FakeGitHub([[RUN_PASSED]], merge_states=["blocked"]), Clock()
    outcome = _run(fake, clock, block_grace=30)
    assert not outcome.merged
    assert outcome.verdict == Verdict(Action.REFUSE, VerdictKind.BLOCKED)
    assert clock.time >= 30


def test_time_spent_waiting_for_checks_does_not_use_up_the_grace() -> None:
    fake = FakeGitHub(
        [[RUN_PENDING]] * 10 + [[RUN_PASSED]],
        merge_states=["blocked"] * 11 + ["clean"],
    )
    outcome = _run(fake, Clock(), block_grace=30)
    assert outcome.merged


def _watch(
    fake: FakeGitHub,
    clock: Clock,
    timeout: float = 1800,
    expected_head: CommitSha | None = None,
) -> watch.Look:
    return watch.wait_for_verdict(
        GitHub("token", transport=fake),
        REPO,
        7,
        checks_only=True,
        sleep=clock.sleep,
        now=clock.now,
        report=lambda _event: None,
        timeout=timeout,
        expected_head=expected_head,
    )


class TestWatchingTheChecksAlone:
    def test_waits_for_every_check_and_changes_nothing(self) -> None:
        fake, clock = FakeGitHub([[], [RUN_PENDING], [RUN_PASSED]]), Clock()
        look = _watch(fake, clock)
        assert look.verdict == Verdict(Action.DONE, VerdictKind.CHECKS_PASSED)
        assert clock.sleeps == [30, 60]
        assert {method for method, _, _ in fake.calls} == {"GET"}

    def test_a_draft_blocked_by_a_review_still_passes(self) -> None:
        fake = FakeGitHub([[RUN_PASSED]], merge_states=["blocked"], draft=True)
        assert _watch(fake, Clock()).verdict.action == Action.DONE

    def test_a_failure_names_the_job_that_failed(self) -> None:
        failed = {**RUN_FAILED, "id": 42, "app": {"slug": "github-actions"}}
        look = _watch(FakeGitHub([[RUN_PENDING, failed]]), Clock())
        assert look.verdict.kind == VerdictKind.CHECKS_FAILED
        assert [check.job for check in look.failed] == [42]

    def test_the_checks_of_the_commit_before_the_push_are_not_judged(self) -> None:
        clock = Clock()
        _watch(FakeGitHub([[RUN_PASSED]]), clock, expected_head=CommitSha("def456"))
        assert clock.time >= 60

    def test_a_conflict_ends_the_wait_for_checks_that_never_start(self) -> None:
        look = _watch(FakeGitHub([[]], merge_states=["dirty"]), Clock())
        assert look.verdict.kind == VerdictKind.CONFLICTS

    def test_the_timeout_returns_what_it_still_waited_for(self) -> None:
        look = _watch(FakeGitHub([[RUN_PENDING]]), Clock(), timeout=30)
        assert look.verdict.action == Action.WAIT

    def test_one_look_does_not_take_missing_checks_for_none(self) -> None:
        github = GitHub("token", transport=FakeGitHub([[]], rules_status=403))
        look = watch.look_at_checks(github, REPO, 7)
        assert look.verdict.kind == VerdictKind.NO_CHECKS_YET
