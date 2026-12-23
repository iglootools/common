"""The session a workspace command starts: the workspace, its listing, GitHub."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import typer

from iglootools.cliwiring import (
    ensure,
    github_client,
    invocation,
    resolve_workspace_or_exit,
    say,
    spinning,
    warn,
)
from iglootools.github.client import GitHub, GitHubError
from iglootools.github.repositories import (
    ListingCacheError,
    OrganizationRepository,
    listing,
    parse_max_age,
)
from iglootools.preflight import requirements
from iglootools.workspace.location import cache_dir


@dataclass(frozen=True)
class Session:
    """The workspace, a GitHub client, and the repositories to work on."""

    workspace: Path
    github: GitHub
    repositories: list[OrganizationRepository]


def start_session(
    ctx: typer.Context,
    *,
    cache_ttl: str,
    refresh: bool,
    announce: Callable[[str], None] = say,
) -> Session:
    """
    Find the workspace and list the organization's repositories, or exit.

    The listing comes from the workspace's cache while younger than *cache_ttl*, unless
    *refresh*, and is kept there whenever the workspace's marker directory exists.
    Archived repositories are left out, and said so: they take no change.
    *announce* prints that, the workspace found and the listing's age; a command
    printing JSON sends them to stderr, keeping stdout to the JSON.
    """
    ensure(ctx, requirements.GITHUB)
    try:
        max_age = parse_max_age(cache_ttl)
    except ValueError:
        warn(f"--cache-ttl takes 7d, 12h, 30m or 0, not {cache_ttl!r}.")
        raise typer.Exit(2) from None
    workspace = resolve_workspace_or_exit(invocation(ctx).root, announce=announce)
    cache = cache_dir(workspace)
    github = github_client(ctx)
    now = datetime.now(UTC)
    try:
        with spinning("Listing the organization's repositories"):
            listed = listing(github, cache, max_age=max_age, refresh=refresh, now=now)
    except GitHubError as error:
        warn(error.detail)
        raise typer.Exit(1) from None
    except ListingCacheError as error:
        warn(
            f"{error.path} cannot be read ({error.detail}); --refresh lists the "
            "repositories again and rewrites it.",
        )
        raise typer.Exit(1) from None
    if listed.cached:
        announce(
            f"Repositories as listed {_ago(now - listed.listed_at)} ago "
            "(--refresh lists them again).",
        )
    found = listed.repositories
    archived = [repository.name for repository in found if repository.archived]
    if archived:
        announce(f"Skipping archived: {', '.join(archived)}.")
    return Session(
        workspace,
        github,
        [repository for repository in found if not repository.archived],
    )


def _ago(age: timedelta) -> str:
    """Say how long ago, to the largest whole unit: 3 days, 5 hours, 12 minutes."""
    days, hours, minutes = age.days, age.seconds // 3600, age.seconds // 60 % 60
    found = next(
        (
            (value, name)
            for value, name in ((days, "day"), (hours, "hour"), (minutes, "minute"))
            if value
        ),
        None,
    )
    if found is None:
        return "less than a minute"
    amount, unit = found
    return f"{amount} {unit}{'' if amount == 1 else 's'}"
