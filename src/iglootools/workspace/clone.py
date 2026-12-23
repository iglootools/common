"""
Clone every repository of the organization that the workspace lacks, and fetch the rest.

Archived repositories are left out: they take no change. A checkout is
`<workspace>/<repository name>`, and one whose origin is another repository, or a
directory there that is not a checkout, is reported rather than touched.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from iglootools.github.client import GitHubError, Repository, origin_repository
from iglootools.process import Run, capture
from iglootools.workspace.repositories import OrganizationRepository


class CloneProtocol(StrEnum):
    """How a missing repository is cloned."""

    SSH = "ssh"
    HTTPS = "https"


def infer_protocol(origins: Sequence[str]) -> CloneProtocol:
    """
    Clone the way the checkouts already there were cloned.

    HTTPS only when there is at least one and every one uses it, so the credentials
    that work for them work for the new ones; SSH otherwise.
    """
    https = bool(origins) and all(url.startswith("https://") for url in origins)
    return CloneProtocol.HTTPS if https else CloneProtocol.SSH


class CloneAction(StrEnum):
    """What clone did to a repository, or would do in a dry run."""

    CLONED = "cloned"
    FETCHED = "fetched"
    PRESENT = "present"
    FAILED = "failed"


class CloneFailureKind(StrEnum):
    """Why clone could not clone or fetch a repository."""

    NOT_A_CHECKOUT = "not-a-checkout"
    ORIGIN_NOT_ON_GITHUB = "origin-not-on-github"
    OTHER_ORIGIN = "other-origin"
    FETCH_FAILED = "fetch-failed"
    CLONE_FAILED = "clone-failed"


@dataclass(frozen=True)
class CloneFailure:
    """
    Why clone failed on one repository, with the fields its kind uses.

    *path* is the directory that is not a checkout; *origin* the repository a checkout's
    origin is instead of *expected*; *error* why its origin is not on GitHub; *url* the
    URL a clone failed from; *stderr* what git said when a fetch or clone failed.
    """

    kind: CloneFailureKind
    path: Path | None = None
    origin: Repository | None = None
    expected: Repository | None = None
    error: GitHubError | None = None
    url: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class CloneResult:
    """What clone did to one repository, and why it failed, if it did."""

    name: str
    action: CloneAction
    failure: CloneFailure | None = None


def checkout_path(workspace: Path, repository: OrganizationRepository) -> Path:
    """Return where *repository* is checked out in *workspace*."""
    return workspace / repository.name


def is_checkout(path: Path) -> bool:
    """Tell whether *path* is a git checkout: its own, or a worktree's `.git` file."""
    return (path / ".git").exists()


def existing_origins(
    workspace: Path,
    repositories: Sequence[OrganizationRepository],
    *,
    run: Run = capture,
) -> list[str]:
    """Return the origin URL of each of *repositories* already checked out."""
    paths = [checkout_path(workspace, found) for found in repositories]
    results = [
        run(["git", "remote", "get-url", "origin"], path)
        for path in paths
        if is_checkout(path)
    ]
    return [result.stdout.strip() for result in results if result.returncode == 0]


def clone_one(
    workspace: Path,
    repository: OrganizationRepository,
    protocol: CloneProtocol,
    *,
    fetch: bool,
    dry_run: bool,
    run: Run = capture,
) -> CloneResult:
    """
    Clone *repository* into *workspace* if it is missing, else fetch it if *fetch*.

    A dry run checks what is there and reports what it would do, running nothing that
    changes the workspace.
    """
    path = checkout_path(workspace, repository)
    if not path.exists():
        return _clone(workspace, repository, protocol, dry_run=dry_run, run=run)
    if not is_checkout(path):
        return CloneResult(
            repository.name,
            CloneAction.FAILED,
            CloneFailure(CloneFailureKind.NOT_A_CHECKOUT, path=path),
        )
    mismatch = origin_mismatch(path, repository, run=run)
    if mismatch:
        return CloneResult(repository.name, CloneAction.FAILED, mismatch)
    if not fetch:
        return CloneResult(repository.name, CloneAction.PRESENT)
    if dry_run:
        return CloneResult(repository.name, CloneAction.FETCHED)
    failure = fetch_origin(path, run=run)
    if failure:
        return CloneResult(repository.name, CloneAction.FAILED, failure)
    return CloneResult(repository.name, CloneAction.FETCHED)


def fetch_origin(path: Path, *, run: Run = capture) -> CloneFailure | None:
    """Fetch and prune origin in the checkout at *path*; return why it failed, if so."""
    result = run(["git", "fetch", "-q", "--prune", "origin"], path)
    return (
        None
        if result.returncode == 0
        else CloneFailure(CloneFailureKind.FETCH_FAILED, stderr=result.stderr.strip())
    )


def _clone(
    workspace: Path,
    repository: OrganizationRepository,
    protocol: CloneProtocol,
    *,
    dry_run: bool,
    run: Run,
) -> CloneResult:
    url = (
        repository.https_url if protocol == CloneProtocol.HTTPS else repository.ssh_url
    )
    if dry_run:
        return CloneResult(repository.name, CloneAction.CLONED)
    result = run(["git", "clone", "-q", url, repository.name], workspace)
    if result.returncode != 0:
        return CloneResult(
            repository.name,
            CloneAction.FAILED,
            CloneFailure(
                CloneFailureKind.CLONE_FAILED,
                url=url,
                stderr=result.stderr.strip(),
            ),
        )
    return CloneResult(repository.name, CloneAction.CLONED)


def origin_mismatch(
    path: Path,
    repository: OrganizationRepository,
    *,
    run: Run,
) -> CloneFailure | None:
    """Return why *path*'s origin is not *repository*, or None when it is."""
    try:
        origin = origin_repository(path, run=run)
    except GitHubError as error:
        return CloneFailure(CloneFailureKind.ORIGIN_NOT_ON_GITHUB, error=error)
    if origin != repository.repository:
        return CloneFailure(
            CloneFailureKind.OTHER_ORIGIN,
            origin=origin,
            expected=repository.repository,
        )
    return None
