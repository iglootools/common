"""The updates Renovate would propose in every checkout of the workspace."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import child_environment
from iglootools.pullrequests.dependencies import lookup
from iglootools.repo import clone
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.workspace import repositories

CONFIG = "renovate.json"


class LookupSkipReason(StrEnum):
    """Why there was nothing to look up in a repository."""

    NOT_CLONED = auto()
    NO_CONFIG = auto()


@dataclass(frozen=True)
class ProjectLookup:
    """What Renovate would propose in the repository *name*, or why that is unknown."""

    name: str
    outcome: lookup.LookupResult | LookupSkipReason | lookup.RenovateError


def look_up_in(
    workspace: Path,
    repository: OrganizationRepository,
    *,
    environ: Mapping[str, str] = os.environ,
    run: lookup.RunRenovate = lookup.run_renovate,
) -> ProjectLookup:
    """
    Return the updates Renovate would propose for *repository*'s checkout.

    Runs the Renovate the project pins, in the project's environment. A failure is the
    outcome, so one project's does not hide the others. Raises GitHubError when there
    is no token.
    """
    path = repositories.checkout_path(workspace, repository)
    if not clone.is_checkout(path):
        return ProjectLookup(repository.name, LookupSkipReason.NOT_CLONED)
    if not (path / CONFIG).is_file():
        return ProjectLookup(repository.name, LookupSkipReason.NO_CONFIG)
    try:
        found = lookup.look_up(
            path,
            # Without --no-deps, mise would first bring the checkout's .venv up to date.
            renovate=("mise", "exec", "--no-deps", "--", "renovate"),
            environ=child_environment(environ),
            run=run,
        )
    except lookup.RenovateError as error:
        return ProjectLookup(repository.name, error)
    return ProjectLookup(repository.name, found)
