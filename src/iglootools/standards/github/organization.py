"""Check the organization's apps, which the shared workflows rely on."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto

from iglootools.services.github.client import GitHub, GitHubError

RENOVATE_APP = "renovate"


LOCK_APP = "iglootools-renovate-lock"


class OrganizationCheckKind(StrEnum):
    """One organization-wide fact the shared workflows rely on."""

    RENOVATE_APP = auto()
    RENOVATE_LOCK_APP = auto()


@dataclass(frozen=True)
class OrganizationCheck:
    """
    An organization-wide fact, checked.

    When it fails, *wrong* names what is off: the repositories the app is installed on
    (`selected`), or `missing`. *error* is GitHub's refusal instead when it would not
    say, which needs an organization owner's token. Whether the lock secrets reach a
    repository is checked with the repository, as `renovate-lock-secrets`.
    """

    kind: OrganizationCheckKind
    passed: bool
    wrong: tuple[str, ...] = ()
    error: GitHubError | None = None


def check_organization(github: GitHub, organization: str) -> list[OrganizationCheck]:
    """
    Check the organization's Renovate apps, as the shared workflows need them.

    Both installed on every repository, so a new one is covered without another step.
    Never raises for a call GitHub refuses: each check fails, saying why.
    """
    kinds = (
        (OrganizationCheckKind.RENOVATE_APP, RENOVATE_APP),
        (OrganizationCheckKind.RENOVATE_LOCK_APP, LOCK_APP),
    )
    try:
        installations = github.get(f"/orgs/{organization}/installations")
    except GitHubError as error:
        return [OrganizationCheck(kind, passed=False, error=error) for kind, _ in kinds]
    selection_by_app = {
        found["app_slug"]: found["repository_selection"]
        for found in installations["installations"]
    }
    return [_installed(kind, app, selection_by_app) for kind, app in kinds]


def _installed(
    kind: OrganizationCheckKind,
    app: str,
    selection_by_app: Mapping[str, str],
) -> OrganizationCheck:
    match selection_by_app.get(app, "missing"):
        case "all":
            return OrganizationCheck(kind, passed=True)
        case selection:
            return OrganizationCheck(kind, passed=False, wrong=(selection,))
