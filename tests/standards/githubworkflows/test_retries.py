import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import pytest

from iglootools.projectfacts.settings import RetryPolicy, RetryWhen
from iglootools.services.github.client import GitHub, Repository
from iglootools.standards.githubworkflows import retries
from iglootools.standards.githubworkflows.cli.retry_scheduled_cmd import format_retry
from iglootools.standards.githubworkflows.retries import (
    Decision,
    Job,
    Outcome,
    ScheduledRun,
)

STARTED_AT = datetime(2026, 12, 29, 6, tzinfo=UTC)
NOW = STARTED_AT + timedelta(hours=3)
POLICY = RetryPolicy("test-macos", RetryWhen.NO_RUNNER)
ANY_FAILURE = RetryPolicy("test-macos", RetryWhen.FAILED, max_retries=2)

NO_RUNNER = (Job("cancelled", had_runner=False),)
"""How GitHub reports a job no runner took, in a run it calls failed."""
OTHER_FAILURE = (Job("failure", had_runner=True),)
"""A failed test, or a job an outage of GitHub failed once it had a runner."""


def _run(
    *,
    status: str = "completed",
    conclusion: str | None = "failure",
    tries: int = 1,
) -> ScheduledRun:
    return ScheduledRun(7, "https://run/7", status, conclusion, STARTED_AT, tries)


@pytest.mark.parametrize(
    ("jobs", "expected"),
    [
        (NO_RUNNER, True),
        ((Job("failure", had_runner=False),), True),
        ((Job("success", had_runner=True), *NO_RUNNER), True),
        ((Job("skipped", had_runner=False), *OTHER_FAILURE), False),
        ((*NO_RUNNER, *OTHER_FAILURE), False),
        ((), False),
    ],
    ids=["cancelled", "failed", "one-of-two", "other", "both", "no-job"],
)
def test_a_run_lacked_a_runner_when_none_took_an_unsuccessful_job(
    jobs: tuple[Job, ...],
    expected: bool,  # noqa: FBT001 - a parametrized value
) -> None:
    assert retries.lacked_runner(jobs) == expected


@pytest.mark.parametrize(
    ("policy", "run", "jobs", "expected"),
    [
        (POLICY, _run(), NO_RUNNER, Decision.RETRY),
        (POLICY, _run(tries=20), NO_RUNNER, Decision.RETRY),
        (POLICY, _run(), OTHER_FAILURE, Decision.HAD_RUNNER),
        (ANY_FAILURE, _run(), NO_RUNNER, Decision.RETRY),
        (ANY_FAILURE, _run(tries=2), OTHER_FAILURE, Decision.RETRY),
        (ANY_FAILURE, _run(tries=3), OTHER_FAILURE, Decision.OUT_OF_RETRIES),
        (POLICY, None, (), Decision.NO_RUN),
        (POLICY, _run(status="queued", conclusion=None), (), Decision.NOT_OVER),
        (POLICY, _run(conclusion="success"), (), Decision.NOT_FAILED),
        (POLICY, _run(conclusion="cancelled"), NO_RUNNER, Decision.NOT_FAILED),
    ],
)
def test_the_policy_decides_whether_a_run_is_retried(
    policy: RetryPolicy,
    run: ScheduledRun | None,
    jobs: tuple[Job, ...],
    expected: Decision,
) -> None:
    assert retries.decide(policy, run, jobs, now=NOW) == expected


def test_a_run_is_given_up_once_its_first_try_is_too_old() -> None:
    last = STARTED_AT + timedelta(days=POLICY.days)
    late = last + timedelta(seconds=1)
    assert retries.decide(POLICY, _run(), NO_RUNNER, now=last) == Decision.RETRY
    assert retries.decide(POLICY, _run(), NO_RUNNER, now=late) == Decision.TOO_OLD


class FakeActions:
    """Answers for one workflow with a failed run, recording what is changed."""

    def __init__(self, *, rerun_status: int = 201) -> None:
        self.rerun_status = rerun_status
        self.posted: list[str] = []

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com/repos/o/r/actions/")
        match method, path:
            case "GET", "workflows/test-macos.yml/runs?event=schedule&per_page=1":
                return 200, json.dumps({"workflow_runs": [RUN]}).encode()
            case "GET", "runs/7/jobs?per_page=100":
                return 200, b'{"jobs": [{"conclusion": "cancelled", "runner_id": 0}]}'
            case "POST", _:
                self.posted.append(path)
                return self.rerun_status, b'{"message": "no"}'
            case _:
                return 404, b'{"message": "Not Found"}'


RUN = {
    "id": 7,
    "html_url": "https://run/7",
    "status": "completed",
    "conclusion": "failure",
    "created_at": "2026-12-29T06:00:00Z",
    "run_attempt": 1,
}


def _retry(
    fake: FakeActions,
    *policies: RetryPolicy,
    dry_run: bool = False,
) -> list[Outcome]:
    return retries.retry_scheduled(
        GitHub("t", fake),
        Repository("o", "r"),
        policies,
        now=NOW,
        dry_run=dry_run,
    )


def test_the_failed_jobs_of_the_run_are_started_again() -> None:
    fake = FakeActions()
    assert _retry(fake, POLICY) == [Outcome(POLICY, _run(), Decision.RETRY)]
    assert fake.posted == ["runs/7/rerun-failed-jobs"]


def test_a_dry_run_decides_the_same_and_starts_nothing() -> None:
    fake = FakeActions()
    assert _retry(fake, POLICY, dry_run=True) == [
        Outcome(POLICY, _run(), Decision.RETRY),
    ]
    assert fake.posted == []


def test_a_workflow_github_does_not_know_leaves_the_others_retried() -> None:
    fake = FakeActions()
    missing, retried = _retry(fake, RetryPolicy("gone", RetryWhen.NO_RUNNER), POLICY)
    assert missing.error is not None
    assert missing.error.status == 404
    assert retried.decision == Decision.RETRY
    assert fake.posted == ["runs/7/rerun-failed-jobs"]


def test_a_retry_github_refuses_keeps_its_error() -> None:
    [outcome] = _retry(FakeActions(rerun_status=403), POLICY)
    assert outcome.error is not None
    assert outcome.error.status == 403


@pytest.mark.parametrize("decision", list(Decision))
def test_every_decision_is_worded_with_the_workflow_s_name(decision: Decision) -> None:
    line = format_retry(Outcome(POLICY, _run(), decision), dry_run=True)
    assert "test-macos: " in line.plain
