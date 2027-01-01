"""
Move every iglootools project in the workspace to a release of common, in parallel.

The workspace is the directory the projects are checked out in, as
iglootools.workspace.location resolves it. Every project is checked before any is
changed, so a problem in one stops the run while nothing has happened yet.
Then each project runs `adopt`, which is safe to run again, in a thread of its own and a
temporary worktree, so the project's checkout is left to whoever works there: the work
is almost all waiting on CI and GitHub, so threads cost nothing. Pushes take turns,
so a credential prompt can never collide with another. Interrupting the run stops every
project at its next poll, and running it again picks up where each one stopped.

No project depends on another today, so they run in any order; docs/internals.md says
what would change if one did.
"""

import threading
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.commonpins import commonreleases, references
from iglootools.foundation import parallel
from iglootools.foundation.process import Run, capture
from iglootools.pins import events, outcome as adoption_outcome
from iglootools.repo import clone
from iglootools.services.github import contents
from iglootools.services.github.client import GitHub, GitHubError, Repository
from iglootools.services.github.repositories import ORGANIZATION, OrganizationRepository
from iglootools.tools.git import local
from iglootools.workspace import repositories as workspace_repositories


@dataclass(frozen=True)
class Project:
    """A checked-out iglootools project: its directory name, root and repository."""

    name: str
    root: Path
    repository: Repository


class SkipKind(StrEnum):
    """Why a directory or project is left out of the run."""

    ARCHIVED = auto()
    OTHER_ORIGIN = auto()
    PINS_NOTHING = auto()
    EXCLUDED = auto()
    NOT_SELECTED = auto()
    NOT_CHECKED_OUT = auto()


@dataclass(frozen=True)
class Skipped:
    """
    A directory or project left out of the run, and why.

    *failure* is what is wrong with the checkout's origin, for OTHER_ORIGIN.
    """

    name: str
    kind: SkipKind
    failure: clone.CloneFailure | None = None


@dataclass(frozen=True)
class Discovery:
    """
    What the workspace holds of the organization.

    The projects that pin common, the repositories passed over with why, and the ones
    with no checkout there, whose pins are read on GitHub instead.
    """

    projects: list[Project]
    skipped: list[Skipped]
    not_checked_out: list[OrganizationRepository]


def discover(
    workspace: Path,
    repositories: Sequence[OrganizationRepository],
    *,
    run: Run = capture,
) -> Discovery:
    """
    Sort the organization's *repositories*, common aside, by what the workspace holds.

    Each is looked for where `workspace checkouts clone` puts it, `<workspace>/<name>`.
    An archived one is passed over, as is a checkout whose origin is another repository.
    """
    found = [
        (repository, _classify(workspace, repository, run=run))
        for repository in repositories
        if repository.name != commonreleases.COMMON.name
    ]
    return Discovery(
        projects=[kind for _, kind in found if isinstance(kind, Project)],
        skipped=[kind for _, kind in found if isinstance(kind, Skipped)],
        not_checked_out=[repository for repository, kind in found if kind is None],
    )


def _classify(
    workspace: Path,
    repository: OrganizationRepository,
    *,
    run: Run,
) -> Project | Skipped | None:
    """Return the project, why it is passed over, or None when it is not checked out."""
    path = workspace_repositories.checkout_path(workspace, repository)
    if repository.archived:
        return Skipped(repository.name, SkipKind.ARCHIVED)
    if not clone.is_checkout(path):
        return None
    mismatch = clone.origin_mismatch(path, repository, run=run)
    if mismatch:
        return Skipped(repository.name, SkipKind.OTHER_ORIGIN, mismatch)
    pinned, _ = references.scan(path, run=run)
    if not pinned:
        return Skipped(repository.name, SkipKind.PINS_NOTHING)
    return Project(repository.name, path, repository.repository)


class SelectionError(ValueError):
    """--only or --exclude named projects the workspace does not have."""

    def __init__(self, unknown: Sequence[str]) -> None:
        """Build the error from the project names the workspace lacks."""
        super().__init__(f"no such project in the workspace: {', '.join(unknown)}")
        self.unknown = tuple(unknown)


def select(
    projects: Sequence[Project],
    only: Sequence[str],
    exclude: Sequence[str],
    *,
    not_checked_out: Sequence[str] = (),
) -> tuple[list[Project], list[Skipped]]:
    """
    Narrow *projects* by --only and --exclude; also return the ones left out.

    *not_checked_out* names the repositories with no checkout, which *exclude* may
    leave out too: one that pins common otherwise stops the adopt. Raises
    SelectionError when either names anything else.
    """
    names = {project.name for project in projects}
    absent = set(exclude) & set(not_checked_out)
    unknown = sorted((set(only) | set(exclude)) - names - absent)
    if unknown:
        raise SelectionError(unknown)
    selected = [
        p for p in projects if (not only or p.name in only) and p.name not in exclude
    ]
    left_out = [
        Skipped(
            p.name,
            SkipKind.EXCLUDED if p.name in exclude else SkipKind.NOT_SELECTED,
        )
        for p in projects
        if p not in selected
    ] + [Skipped(name, SkipKind.EXCLUDED) for name in sorted(absent)]
    return selected, left_out


RENOVATE_CONFIG = "renovate.json"


@dataclass(frozen=True)
class Unchecked:
    """The organization's repositories with no checkout here, sorted by what to do."""

    missing: list[str]
    """Those that pin common, which the run cannot leave out."""
    passed_over: list[Skipped]
    """Those that do not: NOT_CHECKED_OUT, as their renovate.json does not extend
    common."""


def find_unchecked(
    github: GitHub,
    repositories: Sequence[OrganizationRepository],
) -> Unchecked:
    """
    Sort *repositories*, which have no checkout here, by whether they pin common.

    A repository pins common when the renovate.json on its default branch extends a
    preset from common, as every project that adopts common does. Raises GitHubError
    when GitHub cannot be asked.
    """
    pinning = {
        repository.name: extends_common(_renovate_config(github, repository.name))
        for repository in repositories
    }
    return Unchecked(
        missing=[name for name, pins_common in pinning.items() if pins_common],
        passed_over=[
            Skipped(name, SkipKind.NOT_CHECKED_OUT)
            for name, pins_common in pinning.items()
            if not pins_common
        ],
    )


def extends_common(config: str | None) -> bool:
    """Tell whether a Renovate config, None when there is none, names common."""
    return config is not None and commonreleases.COMMON.slug in config


def _renovate_config(github: GitHub, name: str) -> str | None:
    """Return the renovate.json on *name*'s default branch, None when it has none."""
    return contents.read_text(github, Repository(ORGANIZATION, name), RENOVATE_CONFIG)


class ProblemKind(StrEnum):
    """What stops a project from being adopted."""

    ORIGIN_UNREACHABLE = auto()


@dataclass(frozen=True)
class ProjectProblem:
    """What stops a project from being adopted, with git's own message as *stderr*."""

    kind: ProblemKind
    stderr: str


def problems(project: Project, *, run: Run = capture) -> list[ProjectProblem]:
    """
    List what stops *project* from being adopted, without changing it.

    The checkout's own branch and changes do not matter: adopt works in a worktree
    started from GitHub's default branch. Only reaching origin without a prompt does.
    """
    reach = run(["git", "ls-remote", "-q", "origin", "HEAD"], project.root)
    if reach.returncode == 0:
        return []
    return [ProjectProblem(ProblemKind.ORIGIN_UNREACHABLE, reach.stderr.strip())]


type Adopt = Callable[
    [Project, events.Report, Callable[[float], None], AbstractContextManager[object]],
    adoption_outcome.Outcome,
]
"""Adopts one project, reporting events, sleeping through the given function, and
pushing inside the given guard."""


def run_all(
    projects: Sequence[Project],
    adopt_one: Adopt,
    *,
    report: Callable[[str, events.AdoptEvent], None],
    stop: threading.Event,
) -> dict[str, adoption_outcome.Outcome]:
    """
    Adopt every project at once, and return each one's outcome.

    A failure in one project does not stop the others. Setting *stop*, which an
    interrupted run does, ends every project at its next sleep.
    """
    push_guard = threading.Lock()

    def work(project: Project, sleep: parallel.Sleep) -> adoption_outcome.Outcome:
        try:
            return adopt_one(
                project,
                lambda event: report(project.name, event),
                sleep,
                push_guard,
            )
        except parallel.CancelledError as error:
            return adoption_outcome.Outcome(
                adoption_outcome.Result.REFUSED,
                adoption_outcome.OutcomeKind.INTERRUPTED,
                error=error,
            )
        except (GitHubError, local.GitStepError) as error:
            return adoption_outcome.Outcome(
                adoption_outcome.Result.REFUSED,
                adoption_outcome.OutcomeKind.FAILED,
                error=error,
            )
        except adoption_outcome.KeptWorktreeError as error:
            return adoption_outcome.Outcome(
                adoption_outcome.Result.REFUSED,
                adoption_outcome.OutcomeKind.INTERRUPTED
                if isinstance(error.error, parallel.CancelledError)
                else adoption_outcome.OutcomeKind.FAILED,
                error=error,
            )

    outcomes = parallel.each_interruptible(projects, work, stop=stop)
    return {
        project.name: outcome
        for project, outcome in zip(projects, outcomes, strict=True)
    }
