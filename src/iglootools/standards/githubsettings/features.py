"""Compare the settings of a repository that are not rulesets."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import cast

from iglootools.services.github.client import GitHub, GitHubError, Json, Repository
from iglootools.services.github.registry import is_public_image
from iglootools.standards.githubsettings.model import (
    RepositoryFacts,
    Request,
    SettingCheck,
    SettingKind,
    SettingState,
)

LOCK_SECRETS = ("RENOVATE_LOCK_APP_CLIENT_ID", "RENOVATE_LOCK_APP_PRIVATE_KEY")
"""The secrets renovate-mise-lock.yml pushes the regenerated lock with."""


def check_vulnerability_alerts(github: GitHub, repository: Repository) -> SettingCheck:
    """Check Dependabot's alerts are on."""
    path = f"/repos/{repository.slug}/vulnerability-alerts"
    try:
        github.get(path)
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        return SettingCheck(
            SettingKind.VULNERABILITY_ALERTS,
            SettingState.DRIFT,
            ("off",),
            (Request("PUT", path),),
        )
    return SettingCheck(SettingKind.VULNERABILITY_ALERTS, SettingState.OK)


def _enabled_check(github: GitHub, kind: SettingKind, path: str) -> SettingCheck:
    if github.get(path).get("enabled"):
        return SettingCheck(kind, SettingState.OK)
    return SettingCheck(kind, SettingState.DRIFT, ("off",), (Request("PUT", path),))


def check_security_updates(github: GitHub, repository: Repository) -> SettingCheck:
    """Check Dependabot's security updates are on."""
    return _enabled_check(
        github,
        SettingKind.SECURITY_UPDATES,
        f"/repos/{repository.slug}/automated-security-fixes",
    )


def check_private_vulnerability_reporting(
    github: GitHub,
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    """Check it is on."""
    if facts.private:
        return SettingCheck(
            SettingKind.PRIVATE_VULNERABILITY_REPORTING,
            SettingState.UNAVAILABLE,
        )
    return _enabled_check(
        github,
        SettingKind.PRIVATE_VULNERABILITY_REPORTING,
        f"/repos/{repository.slug}/private-vulnerability-reporting",
    )


SECRET_SCANNING = ("secret_scanning", "secret_scanning_push_protection")
"""
The `security_and_analysis` features that keep a secret out of the repository.

Secret scanning reports a secret already pushed; push protection refuses a push that
holds one (cross-cutting-concerns/security.md › Keep secrets out of logs, output
and history).
"""


def check_secret_scanning(
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    """
    Compare secret scanning and its push protection with what every repository has.

    A feature GitHub does not list for the repository, as for a private one without
    the code security product, is unavailable rather than off.
    """
    features = facts.security_and_analysis or {}
    offered = [name for name in SECRET_SCANNING if name in features]
    if not offered:
        return SettingCheck(SettingKind.SECRET_SCANNING, SettingState.UNAVAILABLE)
    off = tuple(
        name
        for name in offered
        if cast("Mapping[str, Json]", features[name]).get("status") != "enabled"
    )
    if not off:
        return SettingCheck(SettingKind.SECRET_SCANNING, SettingState.OK)
    return SettingCheck(
        SettingKind.SECRET_SCANNING,
        SettingState.DRIFT,
        off,
        (
            Request(
                "PATCH",
                f"/repos/{repository.slug}",
                {
                    "security_and_analysis": {
                        name: {"status": "enabled"} for name in off
                    },
                },
            ),
        ),
    )


WORKFLOW_TOKEN = {
    "default_workflow_permissions": "read",
    "can_approve_pull_request_reviews": False,
}
"""The default workflow token: read-only, and unable to approve a pull request."""


def check_workflow_token(github: GitHub, repository: Repository) -> SettingCheck:
    """Compare the token with WORKFLOW_TOKEN."""
    path = f"/repos/{repository.slug}/actions/permissions/workflow"
    live = github.get(path)
    differences = tuple(
        key for key, value in WORKFLOW_TOKEN.items() if live.get(key) != value
    )
    return (
        SettingCheck(
            SettingKind.WORKFLOW_TOKEN,
            SettingState.DRIFT,
            differences,
            (Request("PUT", path, WORKFLOW_TOKEN),),
        )
        if differences
        else SettingCheck(SettingKind.WORKFLOW_TOKEN, SettingState.OK)
    )


def check_lock_secrets(
    github: GitHub,
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    """Check that LOCK_SECRETS reach the repository."""
    if not facts.regenerates_mise_lock:
        return SettingCheck(SettingKind.RENOVATE_LOCK_SECRETS, SettingState.NOT_USED)
    reached = {
        secret["name"]
        for path in ("actions/organization-secrets", "actions/secrets")
        for secret in github.get(f"/repos/{repository.slug}/{path}")["secrets"]
    }
    missing = tuple(name for name in LOCK_SECRETS if name not in reached)
    return (
        SettingCheck(SettingKind.RENOVATE_LOCK_SECRETS, SettingState.DRIFT, missing)
        if missing
        else SettingCheck(SettingKind.RENOVATE_LOCK_SECRETS, SettingState.OK)
    )


def check_public_images(
    github: GitHub,
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    """
    Check that anyone can pull each image the repository publishes.

    Only checked: neither GitHub's REST nor its GraphQL API can change the visibility
    of a package, or tell whether the organization allows public ones.
    """
    images = facts.settings.public_images
    if not images:
        return SettingCheck(SettingKind.PUBLIC_IMAGES, SettingState.NOT_USED)
    owner = repository.owner
    private = tuple(
        image
        for image in images
        if not is_public_image(owner, image, transport=github.transport)
    )
    if not private:
        return SettingCheck(SettingKind.PUBLIC_IMAGES, SettingState.OK)
    return SettingCheck(
        SettingKind.PUBLIC_IMAGES,
        SettingState.DRIFT,
        private,
        pages=(
            f"https://github.com/organizations/{owner}/settings/packages",
            *(
                f"https://github.com/orgs/{owner}/packages/container/{image}/settings"
                for image in private
            ),
        ),
    )
