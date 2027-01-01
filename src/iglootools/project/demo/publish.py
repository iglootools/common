"""
Publish the latest release's demo, through a pull request merged once green.

Takes the recording the demo workflow kept of the release, or has it made, uploads it,
and points the README at it in a temporary worktree, as adopting a release does.

An upload cannot be taken back or repeated without leaving a second copy, so everything
that could make it pointless is checked first: a README already showing the release, and
a branch or a pull request an earlier run left. docs/internals.md › Publishing a demo
once.
"""

import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.project.demo import player, recordings, upload
from iglootools.project.demo.record import title as recording_title
from iglootools.project.demo.recordings import Release
from iglootools.project.demo.upload import (
    Capture,
    DemoError,
    DemoErrorKind,
    WorkflowRun,
)
from iglootools.projectfacts.metadata import Project
from iglootools.pullrequests import landing, pulls, watch
from iglootools.pullrequests.events import Opened, Pushed
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git import local, worktree

type FetchTitle = Callable[[str], str | None]
"""Returns the title of the recording published at an address, None without one."""


class PlanKind(StrEnum):
    """What is left to do to publish a release's demo."""

    ALREADY_SHOWN = auto()
    ALREADY_MERGED = auto()
    CLOSED_UNMERGED = auto()
    RESUME = auto()
    FINISH_BRANCH = auto()
    UPLOAD = auto()
    WAIT = auto()
    RECORD = auto()


@dataclass(frozen=True)
class PublishPlan:
    """
    How *release*'s demo will be published: on *branch*, in a pull request to *base*.

    *title* is the one its recording has. The fields *kind* uses: *pull_number*, the
    pull request an earlier run opened (ALREADY_MERGED, CLOSED_UNMERGED, RESUME);
    *run_id*, the workflow run to take the recording from (UPLOAD) or to wait for
    first (WAIT); *url*, the recording *branch* already links to (FINISH_BRANCH).
    """

    kind: PlanKind
    release: Release
    title: str
    base: str
    branch: str
    pull_number: int | None = None
    run_id: str = ""
    url: str = ""


@dataclass(frozen=True)
class Awaiting:
    """A progress event: waiting for run *run_id*, started by something else."""

    run_id: str


@dataclass(frozen=True)
class Dispatched:
    """A progress event: started run *run_id*, to record the release *tag*."""

    run_id: str
    tag: str


@dataclass(frozen=True)
class Uploaded:
    """A progress event: the recording is published at *url*."""

    url: str


type PublishEvent = Awaiting | Dispatched | Uploaded | Pushed | Opened | watch.Waiting
"""A step of publishing the demo, as it happens."""

type Report = Callable[[PublishEvent], None]
"""Receives each event of publishing the demo as it happens."""


@dataclass(frozen=True)
class PublishResult:
    """
    How carrying out *plan* ended: its pull request, and what landing it did.

    *landed* is None when there was nothing to land, or merging was not asked for.
    """

    plan: PublishPlan
    pull_number: int | None = None
    landed: landing.Landed | None = None

    @property
    def succeeded(self) -> bool:
        """Tell whether the demo is published, or its pull request open as asked."""
        if self.plan.kind is PlanKind.CLOSED_UNMERGED:
            return False
        return self.landed is None or self.landed.merge.merged


def branch_name(release: Release) -> str:
    """Return the name of the branch that publishes *release*'s demo."""
    return f"docs/demo-{release.tag}"


def plan_publishing(
    project: Project,
    github: GitHub,
    repository: Repository,
    *,
    fetch_title: FetchTitle = player.fetch_title,
    run: Run = capture,
) -> PublishPlan:
    """
    Read what publishing the latest release's demo still takes; change nothing.

    Fetches origin's branches, and downloads recordings to read which release they are
    of. Raises DemoError when there is no release or no embed to repoint, or when
    something cannot be read; GitHubError and GitStepError when GitHub or git fails.
    """
    root = project.root
    release = recordings.latest_release(github, repository)
    base = pulls.default_branch(github, repository)
    branch = branch_name(release)
    title = recording_title(project.name, release.version)

    def plan(
        kind: PlanKind,
        *,
        pull_number: int | None = None,
        run_id: str = "",
        url: str = "",
    ) -> PublishPlan:
        return PublishPlan(
            kind,
            release,
            title,
            base,
            branch,
            pull_number=pull_number,
            run_id=run_id,
            url=url,
        )

    local.git(root, "fetch", "-q", "origin", base, run=run)
    shown = _embedded_at(project, f"origin/{base}", run=run)
    if shown is None:
        raise DemoError(DemoErrorKind.NO_EMBED)
    if fetch_title(shown) == title:
        return plan(PlanKind.ALREADY_SHOWN)
    match pulls.latest_pull(github, repository, branch):
        case pulls.PullState.MERGED, number:
            return plan(PlanKind.ALREADY_MERGED, pull_number=number)
        case pulls.PullState.CLOSED, number:
            return plan(PlanKind.CLOSED_UNMERGED, pull_number=number)
        case pulls.PullState.OPEN, number:
            return plan(PlanKind.RESUME, pull_number=number)
        case _:
            pass  # no pull request yet: look for what an earlier run left, below
    left = _left_on_branch(project, branch, run=run)
    if left is not None and fetch_title(left) == title:
        return plan(PlanKind.FINISH_BRANCH, url=left)
    saved = _find_saved(project, github, repository, release, title, run=run)
    if saved is not None:
        return plan(PlanKind.UPLOAD, run_id=saved.run_id)
    in_flight = recordings.find_run_in_flight(
        github,
        repository,
        project.demo,
        since=release.committed_at,
        branches=frozenset({base, release.tag}),
    )
    if in_flight is not None:
        return plan(PlanKind.WAIT, run_id=in_flight.run_id)
    return plan(PlanKind.RECORD)


def _embedded_at(project: Project, ref: str, *, run: Run) -> str | None:
    """Return the recording the README links to at the commit *ref*, if any."""
    readme = project.demo.readme.relative_to(project.root).as_posix()
    shown = local.git(project.root, "show", f"{ref}:{readme}", run=run)
    return upload.embedded_url(shown)


def _left_on_branch(project: Project, branch: str, *, run: Run) -> str | None:
    """Return the recording *branch* links to, if an earlier run left the branch."""
    match worktree.read_start(project.root, branch, run=run):
        case worktree.Start.NEW:
            return None
        case worktree.Start.LOCAL:
            return _embedded_at(project, f"refs/heads/{branch}", run=run)
        case worktree.Start.REMOTE:
            local.git(project.root, "fetch", "-q", "origin", branch, run=run)
            return _embedded_at(project, f"refs/remotes/origin/{branch}", run=run)


def _find_saved(
    project: Project,
    github: GitHub,
    repository: Repository,
    release: Release,
    title: str,
    *,
    run: Run,
) -> WorkflowRun | None:
    """Return the newest run that holds a recording called *title*, None if none."""
    runs = recordings.runs_with_recording(
        github,
        repository,
        project.demo,
        since=release.committed_at,
    )
    return next(
        (each for each in runs if _title_in(project, each, run=run) == title),
        None,
    )


def _title_in(project: Project, recorded: WorkflowRun, *, run: Run) -> str | None:
    """Return the title of the recording the run *recorded* kept."""
    with tempfile.TemporaryDirectory() as directory:
        return upload.cast_title(
            upload.download_cast(
                project.demo,
                recorded.run_id,
                Path(directory),
                run=_running_in(project.root, run),
            ),
        )


def _running_in(root: Path, run: Run) -> Capture:
    """Return *run* in *root*, a missing program raised as a DemoError."""

    def run_there(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        try:
            return run(command, root)
        except FileNotFoundError as error:
            raise DemoError(DemoErrorKind.TOOL_MISSING, command) from error

    return run_there


def publish(
    project: Project,
    github: GitHub,
    repository: Repository,
    plan: PublishPlan,
    *,
    merge_it: bool,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> PublishResult:
    """
    Carry out *plan*, and merge its pull request once green if *merge_it*.

    The checkout is never switched: its default branch is fast-forwarded after the
    merge where that is safe. Raises DemoError when recording or uploading fails,
    GitStepError when a git step does, and GitHubError when GitHub refuses.
    """
    match plan.kind:
        case (
            PlanKind.ALREADY_SHOWN | PlanKind.ALREADY_MERGED | PlanKind.CLOSED_UNMERGED
        ):
            return PublishResult(plan, plan.pull_number)
        case PlanKind.RESUME if plan.pull_number is not None:
            number = plan.pull_number
            report(Opened(repository, number, resumed=True))
        case _:
            url = plan.url or _upload_recording(
                project,
                github,
                repository,
                plan,
                report=report,
                sleep=sleep,
                now=now,
                run=run,
            )
            _push_link(project, plan, url, run=run, make_dir_fn=make_dir_fn)
            report(Pushed(plan.branch))
            number = landing.propose(
                github,
                repository,
                head=plan.branch,
                base=plan.base,
                title=_subject(plan),
                body=_body(plan, url),
                report=report,
            )
    if not merge_it:
        return PublishResult(plan, number)
    return PublishResult(
        plan,
        number,
        landing.land(
            project.root,
            github,
            repository,
            number,
            branch=plan.branch,
            base=plan.base,
            skip_fast_forward=False,
            report=report,
            sleep=sleep,
            now=now,
            run=run,
        ),
    )


def _subject(plan: PublishPlan) -> str:
    return f"docs(readme): show the demo of {plan.release.tag}"


def _body(plan: PublishPlan, url: str) -> str:
    return (
        f"Links the README to the recording CI made of {plan.release.tag}, uploaded\n"
        f"by `iglootools repo demo publish`:\n\n{url}"
    )


def _upload_recording(
    project: Project,
    github: GitHub,
    repository: Repository,
    plan: PublishPlan,
    *,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run,
) -> str:
    """Upload the release's recording, made first if need be; return its address."""
    run_there = _running_in(project.root, run)
    run_id = _recorded_run(
        project,
        github,
        repository,
        plan,
        report=report,
        sleep=sleep,
        now=now,
        run=run,
    )
    with tempfile.TemporaryDirectory() as directory:
        cast = upload.download_cast(
            project.demo,
            run_id,
            Path(directory),
            run=run_there,
        )
        found = upload.cast_title(cast)
        if found != plan.title:
            raise DemoError(
                DemoErrorKind.OTHER_RECORDING,
                run_id=run_id,
                title=found or "",
            )
        printed = upload.upload(cast, run=run_there)
    url = upload.recording_url(printed)
    if url is None:
        raise DemoError(DemoErrorKind.NO_RECORDING_URL, stderr=printed.strip())
    report(Uploaded(url))
    return url


def _recorded_run(
    project: Project,
    github: GitHub,
    repository: Repository,
    plan: PublishPlan,
    *,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run,
) -> str:
    """Return the run that recorded the release, once it has: a new one if need be."""
    if plan.kind is PlanKind.UPLOAD:
        return plan.run_id
    if plan.kind is PlanKind.WAIT:
        report(Awaiting(plan.run_id))
        recordings.wait_for_run(github, repository, plan.run_id, sleep=sleep, now=now)
        saved = _find_saved(
            project,
            github,
            repository,
            plan.release,
            plan.title,
            run=run,
        )
        if saved is not None:
            return saved.run_id
    run_id = recordings.dispatch(
        github,
        repository,
        project.demo,
        ref=plan.base,
        tag=plan.release.tag,
    )
    report(Dispatched(run_id, plan.release.tag))
    if not recordings.wait_for_run(github, repository, run_id, sleep=sleep, now=now):
        raise DemoError(DemoErrorKind.RUN_FAILED, run_id=run_id)
    return run_id


def _push_link(
    project: Project,
    plan: PublishPlan,
    url: str,
    *,
    run: Run,
    make_dir_fn: worktree.MakeDirFn,
) -> None:
    """Commit the README linking to *url* on the plan's branch, and push it."""
    root, settings = project.root, project.demo
    with worktree.worktree_at_base(
        root,
        plan.base,
        name=f"demo-{project.name}",
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        start = worktree.read_start(root, plan.branch, run=run)
        worktree.switch_to(work, plan.branch, start, run=run)
        _write_link(work / settings.readme.relative_to(root), url)
        local.commit_and_push(
            work,
            [settings.readme.relative_to(root).as_posix()],
            f"{_subject(plan)}\n\n{_body(plan, url)}",
            plan.branch,
            run=run,
        )


def _write_link(readme: Path, url: str) -> None:
    updated = upload.apply_embed(readme.read_text(encoding="utf-8"), url)
    if not updated.found:
        raise DemoError(DemoErrorKind.NO_EMBED)
    readme.write_text(updated.content, encoding="utf-8")
