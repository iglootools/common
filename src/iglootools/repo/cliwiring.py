"""The repository a repo command works on: the one checked out at --root."""

from pathlib import Path

import typer

from iglootools.cliwiring.console import warn
from iglootools.cliwiring.invocation import invocation
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.services.github.cliwiring.session import github_session
from iglootools.services.github.ratelimit import RateLimitPause
from iglootools.services.github.repositories import (
    OrganizationRepository,
    get_repository,
)


def this_repository(
    ctx: typer.Context,
    *,
    pause: RateLimitPause | None = None,
) -> tuple[GitHub, OrganizationRepository, Path]:
    """
    Return a GitHub client, the repository checked out at --root, and its checkout.

    The repository is the checkout's origin; exits 2 when that is no GitHub
    repository, and 1 when GitHub cannot describe it. With *pause*, the client waits
    for GitHub's rate limit to reset instead of failing.
    """
    ensure(ctx, requirements.GITHUB)
    root = invocation(ctx).root
    repository, github = github_session(ctx, None, pause=pause)
    try:
        return github, get_repository(github, repository), root
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None
