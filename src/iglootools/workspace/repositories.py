"""
Find where the workspace's repositories are checked out: `<workspace>/<name>`.

What a repository's own checkout is, and how it is cloned, is in iglootools.repo.
"""

from collections.abc import Sequence
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.repo.clone import is_checkout
from iglootools.services.github.repositories import OrganizationRepository


def checkout_path(workspace: Path, repository: OrganizationRepository) -> Path:
    """Return where *repository* is checked out in *workspace*."""
    return workspace / repository.name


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
