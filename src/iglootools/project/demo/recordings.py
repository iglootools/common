"""The demo workflow's runs on GitHub, and the release each one records."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from urllib.parse import urlencode

from iglootools.project.demo.upload import DemoError, DemoErrorKind
from iglootools.projectfacts.metadata import DemoSettings
from iglootools.services.github.client import GitHub, GitHubError, Json, Repository


@dataclass(frozen=True)
class WorkflowRun:
    """A run of the demo workflow: its id, and when it started."""

    run_id: str
    created_at: str


@dataclass(frozen=True)
class Release:
    """
    A project's release: its tag, and when the commit it names was made.

    A recording of the release is newer than that commit. It can be older than the
    release's own publication, when pushing the tag is what started the workflow.
    """

    tag: str
    committed_at: str

    @property
    def version(self) -> str:
        """Return the version the package has when built from the tag."""
        return self.tag.removeprefix("v")


def latest_release(github: GitHub, repository: Repository) -> Release:
    """
    Return the release GitHub shows as the latest.

    Raises DemoError(NO_RELEASE) when there is none, and GitHubError.
    """
    try:
        found = github.get(f"/repos/{repository.slug}/releases/latest")
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        raise DemoError(DemoErrorKind.NO_RELEASE) from error
    return Release(str(found["tag_name"]), str(found["created_at"]))


def _parse_run(run: Json) -> WorkflowRun:
    return WorkflowRun(run_id=str(run["id"]), created_at=str(run["created_at"]))


def runs_with_recording(
    github: GitHub,
    repository: Repository,
    settings: DemoSettings,
    *,
    since: str,
) -> list[WorkflowRun]:
    """
    List the successful runs since *since* that still hold a recording, newest first.

    Starts from the artifacts, not the runs: a run that found no release to record
    succeeds without one, and a run that failed keeps the cast of what went wrong.
    """
    query = urlencode({"name": settings.artifact, "per_page": 100})
    listed = github.get(f"/repos/{repository.slug}/actions/artifacts?{query}")
    oldest = datetime.fromisoformat(since)
    holding = [
        artifact["workflow_run"]["id"]
        for artifact in listed["artifacts"]
        if not artifact["expired"]
        and datetime.fromisoformat(artifact["created_at"]) >= oldest
    ]
    runs = [_fetch_run(github, repository, str(run_id)) for run_id in holding]
    return sorted(
        (_parse_run(run) for run in runs if run["conclusion"] == "success"),
        key=lambda run: run.created_at,
        reverse=True,
    )


def find_run_in_flight(
    github: GitHub,
    repository: Repository,
    settings: DemoSettings,
    *,
    since: str,
    branches: frozenset[str],
) -> WorkflowRun | None:
    """
    Return the newest unfinished run on one of *branches* since *since*, None if none.

    Waiting for it is not only cheaper than starting another: the workflow's concurrency
    group would cancel it.
    """
    query = urlencode({"created": f">={since}", "per_page": 100})
    listed = github.get(
        f"/repos/{repository.slug}/actions/workflows/{settings.workflow}/runs?{query}",
    )
    return next(
        (
            _parse_run(run)
            for run in listed["workflow_runs"]
            if run["status"] != "completed" and run["head_branch"] in branches
        ),
        None,
    )


def dispatch(
    github: GitHub,
    repository: Repository,
    settings: DemoSettings,
    *,
    ref: str,
    tag: str,
) -> str:
    """
    Start the demo workflow of *ref* to record the release *tag*; return the run's id.

    Raises DemoError(RUN_NOT_NAMED) when GitHub started it without saying which run it
    is, and GitHubError when it did not start it.
    """
    reply = github.request(
        "POST",
        f"/repos/{repository.slug}/actions/workflows/{settings.workflow}/dispatches",
        # Without return_run_details, GitHub answers with no body, as `gh` notes it
        # still may with it.
        {"ref": ref, "inputs": {"tag": tag}, "return_run_details": True},
    )
    match reply:
        case {"workflow_run_id": int(run_id)}:
            return str(run_id)
        case _:
            raise DemoError(DemoErrorKind.RUN_NOT_NAMED)


def wait_for_run(
    github: GitHub,
    repository: Repository,
    run_id: str,
    *,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    timeout: float = 1800,
    interval: float = 20,
) -> bool:
    """
    Wait for the run *run_id* to finish, and tell whether it succeeded.

    Raises DemoError(RUN_TIMED_OUT) when it is still going after *timeout* seconds.
    """
    start = now()
    while True:
        run = _fetch_run(github, repository, run_id)
        if run["status"] == "completed":
            return bool(run["conclusion"] == "success")
        if now() - start >= timeout:
            raise DemoError(DemoErrorKind.RUN_TIMED_OUT, run_id=run_id)
        sleep(interval)


def _fetch_run(github: GitHub, repository: Repository, run_id: str) -> Json:
    return github.get(f"/repos/{repository.slug}/actions/runs/{run_id}")
