"""
The checks on a pull request's head commit, and those its base branch requires.

- Every check run on the head commit counts, not only the latest per name. Reopening a
  pull request starts a second run of the same workflow, and the ruleset waits for it.
- A workflow run that was cancelled for a newer one does not count. GitHub sometimes
  starts two runs for one push, and the workflow's concurrency group cancels the first.
  Its jobs then read as cancelled, and a job that sums them up as failed, whatever the
  second run finds. A cancelled run that nothing replaced still counts as failed.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from iglootools.foundation.versions import CommitSha
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
    Json,
    RateLimitedError,
    Repository,
)

FAILED_CONCLUSIONS = frozenset(
    {
        "failure",
        "cancelled",
        "timed_out",
        "action_required",
        "stale",
        "startup_failure",
    },
)


FAILED_STATES = frozenset({"failure", "error"})


@dataclass(frozen=True)
class Check:
    """
    A check run, or a commit status, on the pull request's head commit.

    *job* is the ID of the GitHub Actions job behind it, None for any other check.
    """

    name: str
    done: bool
    failed: bool
    job: int | None = None


@dataclass(frozen=True)
class WorkflowRun:
    """A run of a GitHub Actions workflow, and the check suite that holds its jobs."""

    suite: int
    workflow: int
    event: str
    branch: str
    number: int
    done: bool
    cancelled: bool

    def replaces(self, other: WorkflowRun) -> bool:
        """Tell whether this is a newer run of the same workflow, for the same event."""
        return self.number > other.number and (
            (self.workflow, self.event, self.branch)
            == (other.workflow, other.event, other.branch)
        )


def parse_workflow_runs(data: Json) -> list[WorkflowRun]:
    """Parse GitHub's JSON for the workflow runs of a commit."""
    return [
        WorkflowRun(
            suite=run["check_suite_id"],
            workflow=run["workflow_id"],
            event=run["event"],
            branch=run.get("head_branch") or "",
            number=run["run_number"],
            done=run["status"] == "completed",
            cancelled=run.get("conclusion") == "cancelled",
        )
        for run in data.get("workflow_runs", [])
    ]


def parse_checks(
    check_runs: Json,
    combined_status: Json,
    workflow_runs: Sequence[WorkflowRun] = (),
) -> list[Check]:
    """
    Parse a commit's check runs and its combined status into one list of checks.

    Leaves out the jobs of each of *workflow_runs* that was cancelled for a newer one.
    The failed jobs of a replaced run that has not ended count as pending: only its end
    says whether they failed or the run was being cancelled.
    """
    replaced = {
        run.suite: run
        for run in workflow_runs
        if any(other.replaces(run) for other in workflow_runs)
    }
    runs = [
        _parse_check_run(run, replaced.get(suite))
        for run in check_runs.get("check_runs", [])
        if (suite := _suite_of(run)) not in replaced or not replaced[suite].cancelled
    ]
    statuses = [
        Check(
            name=status["context"],
            done=status["state"] != "pending",
            failed=status["state"] in FAILED_STATES,
        )
        for status in combined_status.get("statuses", [])
    ]
    return runs + statuses


def _parse_check_run(data: Json, replaced: WorkflowRun | None) -> Check:
    """Parse a check run, a job of the *replaced* workflow run if there is one."""
    failed = data.get("conclusion") in FAILED_CONCLUSIONS
    undecided = failed and replaced is not None and not replaced.done
    return Check(
        name=data["name"],
        done=data["status"] == "completed" and not undecided,
        failed=failed and not undecided,
        job=_job_of(data),
    )


def _job_of(check_run: Json) -> int | None:
    """Return the ID of a check run's GitHub Actions job, None from another app."""
    match check_run:
        case {"id": int(job), "app": {"slug": "github-actions"}}:
            # GitHub gives a job and its check run the same ID.
            return job
        case _:
            return None


def _suite_of(check_run: Json) -> int | None:
    """Return the ID of a check run's suite, None when GitHub names none."""
    match check_run:
        case {"check_suite": {"id": int(suite)}}:
            return suite
        case _:
            return None


def parse_required(rules: Json) -> frozenset[str]:
    """Return the names of the checks a branch's rules require."""
    return frozenset(
        check["context"]
        for rule in rules
        if rule.get("type") == "required_status_checks"
        for check in rule.get("parameters", {}).get("required_status_checks", [])
    )


def fetch_checks(github: GitHub, repository: Repository, sha: CommitSha) -> list[Check]:
    """
    Fetch every check run and commit status on commit *sha*.

    Fetches its workflow runs too, but only when a check failed: they decide nothing
    else, and each request counts against the rate limit.
    """
    base = f"/repos/{repository.slug}/commits/{sha}"
    check_runs = github.get(f"{base}/check-runs?per_page=100")
    status = github.get(f"{base}/status")
    checks = parse_checks(check_runs, status)
    if not any(check.failed for check in checks):
        return checks
    workflow_runs = github.get(
        f"/repos/{repository.slug}/actions/runs?head_sha={sha}&per_page=100",
    )
    return parse_checks(check_runs, status, parse_workflow_runs(workflow_runs))


def fetch_required(
    github: GitHub,
    repository: Repository,
    branch: str,
) -> frozenset[str]:
    """
    Return the checks the rulesets on *branch* require; none without rulesets.

    A private repository on a free plan answers 403 or 404: it has no rulesets to read.
    Raises RateLimitedError for the 403 of a rate limit, which says nothing about them,
    and GitHubError for any other refusal.
    """
    try:
        return parse_required(
            github.get(f"/repos/{repository.slug}/rules/branches/{branch}"),
        )
    except RateLimitedError:
        raise
    except GitHubError as error:
        if error.status in (403, 404):
            return frozenset()
        raise
