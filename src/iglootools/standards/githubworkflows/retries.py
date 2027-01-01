"""
Run a failed scheduled run again, for the type of failure its workflow's policy names.

A workflow on a schedule that fails waits for its next turn, a week for most. The shared
retry workflow (reusable-retry-scheduled-workflows.yml) runs this every few hours
instead: for each workflow with a `[tool.iglootools.workflows.retry.<name>]`, it looks
at the last scheduled run, and restarts its failed jobs when the policy covers them.

There are two types of failure so far: a lack of runner, which GitHub fails a job for
within 15 minutes, as it often does for a Mac with Apple silicon, and any failure.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum, auto

from iglootools.projectfacts.settings import RetryPolicy, RetryWhen
from iglootools.services.github.client import GitHub, GitHubError, Json, Repository

_FAILED_RUN = frozenset({"failure", "timed_out"})
"""The conclusions of a failed run: a cancelled one was stopped on purpose."""
_NO_RUNNER = 0
"""The runner id GitHub gives a job that no runner took."""
_FINE_JOB = frozenset({"success", "skipped", "neutral"})
_COMPLETED = "completed"


@dataclass(frozen=True)
class Job:
    """A job of a run's last try: how it ended, and whether a runner took it."""

    conclusion: str | None
    had_runner: bool


@dataclass(frozen=True)
class ScheduledRun:
    """A run its schedule started, as it stands."""

    id: int
    url: str
    status: str
    conclusion: str | None
    created_at: datetime
    """When it was first started, whatever the number of tries since."""
    tries: int
    """How many times it was started: 1 before any retry."""

    @property
    def failed(self) -> bool:
        """Whether the run is over, and failed."""
        return self.status == _COMPLETED and self.conclusion in _FAILED_RUN


class Decision(StrEnum):
    """What to do about a workflow's last scheduled run, and why."""

    RETRY = auto()
    NO_RUN = auto()
    """The schedule started no run yet."""
    NOT_OVER = auto()
    NOT_FAILED = auto()
    HAD_RUNNER = auto()
    """A runner took a job that then failed, which `no-runner` does not cover."""
    TOO_OLD = auto()
    OUT_OF_RETRIES = auto()


def lacked_runner(jobs: tuple[Job, ...]) -> bool:
    """
    Whether no runner took any unsuccessful job among *jobs*, and there is at least one.

    The runner, not the conclusion or the steps: GitHub calls such a job cancelled in a
    run it calls failed, and an outage can fail a job that has a runner before a step.
    """
    unsuccessful = [job for job in jobs if job.conclusion not in _FINE_JOB]
    return bool(unsuccessful) and not any(job.had_runner for job in unsuccessful)


def decide(
    policy: RetryPolicy,
    run: ScheduledRun | None,
    jobs: tuple[Job, ...],
    *,
    now: datetime,
) -> Decision:
    """Decide what *policy* says of *run*, whose last try had *jobs*, at *now*."""
    if run is None:
        return Decision.NO_RUN
    elif run.status != _COMPLETED:
        return Decision.NOT_OVER
    elif not run.failed:
        return Decision.NOT_FAILED
    elif policy.when == RetryWhen.NO_RUNNER and not lacked_runner(jobs):
        return Decision.HAD_RUNNER
    elif now - run.created_at > timedelta(days=policy.days):
        return Decision.TOO_OLD
    elif run.tries > policy.max_retries:
        return Decision.OUT_OF_RETRIES
    else:
        return Decision.RETRY


@dataclass(frozen=True)
class Outcome:
    """What was decided for one workflow, or why GitHub could not be asked."""

    policy: RetryPolicy
    run: ScheduledRun | None = None
    decision: Decision | None = None
    """None when reading the run failed, which *error* then says."""
    error: GitHubError | None = None
    """Why reading the run, or restarting it, failed."""


def find_last_run(
    github: GitHub,
    repository: Repository,
    workflow: str,
) -> ScheduledRun | None:
    """Return the last run *workflow*'s schedule started, None before the first."""
    found = github.get(
        f"/repos/{repository.slug}/actions/workflows/{workflow}.yml/runs"
        "?event=schedule&per_page=1",
    )
    return next(map(_parse_run, found["workflow_runs"]), None)


def _parse_run(run: Json) -> ScheduledRun:
    return ScheduledRun(
        id=int(run["id"]),
        url=str(run["html_url"]),
        status=str(run["status"]),
        conclusion=run["conclusion"],
        created_at=datetime.fromisoformat(run["created_at"]),
        tries=int(run["run_attempt"]),
    )


def read_jobs(
    github: GitHub,
    repository: Repository,
    run: ScheduledRun,
) -> tuple[Job, ...]:
    """Return the jobs of *run*'s last try, the first 100 when it has more."""
    path = f"/repos/{repository.slug}/actions/runs/{run.id}/jobs?per_page=100"
    return tuple(
        Job(conclusion=job["conclusion"], had_runner=job["runner_id"] != _NO_RUNNER)
        for job in github.get(path)["jobs"]
    )


def retry_scheduled(
    github: GitHub,
    repository: Repository,
    policies: tuple[RetryPolicy, ...],
    *,
    now: datetime,
    dry_run: bool,
) -> list[Outcome]:
    """
    Restart the last scheduled run of each workflow whose policy says to.

    A workflow GitHub fails for keeps its error in its outcome, and the others are still
    looked at. With *dry_run*, nothing is restarted, and the decisions are the same.
    """
    planned = [_plan(github, repository, policy, now=now) for policy in policies]
    if dry_run:
        return planned
    else:
        return [_carry_out(github, repository, outcome) for outcome in planned]


def _plan(
    github: GitHub,
    repository: Repository,
    policy: RetryPolicy,
    *,
    now: datetime,
) -> Outcome:
    try:
        run = find_last_run(github, repository, policy.workflow)
        jobs = (
            read_jobs(github, repository, run) if run is not None and run.failed else ()
        )
    except GitHubError as error:
        return Outcome(policy, error=error)
    return Outcome(policy, run, decide(policy, run, jobs, now=now))


def _carry_out(github: GitHub, repository: Repository, planned: Outcome) -> Outcome:
    match planned:
        case Outcome(run=ScheduledRun(id=run_id), decision=Decision.RETRY):
            path = f"/repos/{repository.slug}/actions/runs/{run_id}/rerun-failed-jobs"
            try:
                github.request("POST", path)
            except GitHubError as error:
                return Outcome(planned.policy, planned.run, planned.decision, error)
            return planned
        case _:
            return planned
