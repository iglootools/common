"""The session a workspace command starts: the workspace, its listing, GitHub."""

import os
import shlex
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import typer

from iglootools.cliwiring.console import say, spinning, warn
from iglootools.cliwiring.invocation import invocation
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
)
from iglootools.services.github.cliwiring.session import github_client
from iglootools.services.github.ratelimit import RateLimitPause
from iglootools.services.github.repositories import (
    ListingCacheError,
    OrganizationRepository,
    listing,
    parse_max_age,
)
from iglootools.workspace.location import (
    ENVIRONMENT_VARIABLE,
    SENTINEL,
    WorkspaceError,
    WorkspaceErrorKind,
    WorkspaceSource,
    cache_dir,
    resolve_workspace,
)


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
    pause: RateLimitPause | None = None,
) -> Session:
    """
    Find the workspace and list the organization's repositories, or exit.

    The listing comes from the workspace's cache while younger than *cache_ttl*, unless
    *refresh*, and is kept there whenever the workspace's marker directory exists.
    Archived repositories are left out, and said so: they take no change.
    *announce* prints that, the workspace found and the listing's age; a command
    printing JSON sends them to stderr, keeping stdout to the JSON. With *pause*, the
    client waits for GitHub's rate limit to reset instead of failing.
    """
    ensure(ctx, requirements.GITHUB)
    try:
        max_age = parse_max_age(cache_ttl)
    except ValueError:
        warn(f"--cache-ttl takes 7d, 12h, 30m or 0, not {cache_ttl!r}.")
        raise typer.Exit(2) from None
    workspace = _resolve_workspace_or_exit(invocation(ctx).root, announce=announce)
    cache = cache_dir(workspace)
    github = github_client(ctx, pause=pause)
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


def _resolve_workspace_or_exit(
    root: Path,
    *,
    announce: Callable[[str], None] = say,
) -> Path:
    """Return the workspace, saying what named it; exit 2, saying how to name one."""
    try:
        found = resolve_workspace(root, environ=os.environ)
    except WorkspaceError as error:
        warn(_describe_workspace_error(error))
        raise typer.Exit(2) from None
    named_by = {
        WorkspaceSource.ENVIRONMENT: f"${ENVIRONMENT_VARIABLE}",
        WorkspaceSource.SENTINEL: f"its {SENTINEL} directory",
    }[found.source]
    announce(f"Workspace: {found.path} (from {named_by}).")
    return found.path


def _describe_workspace_error(error: WorkspaceError) -> str:
    """Say why there is no workspace, and how to name one, with a path to copy."""
    # The projects most likely sit beside common, so its parent is the suggestion.
    suggested = shlex.quote(str(error.start.parent))
    # The directory first and always: an agent's shell, or an editor's task runner,
    # does not read the shell profile the variable lives in, so it sees only the
    # directory.
    mark = (
        "Mark the directory your iglootools projects are checked out in:\n"
        f"  mkdir -p {suggested}/{SENTINEL}"
    )
    override = (
        f"Optionally, to point a shell at another workspace, set "
        f"{ENVIRONMENT_VARIABLE}, which wins over the directory:\n"
        f"  export {ENVIRONMENT_VARIABLE}={suggested}"
    )
    match error.kind:
        case WorkspaceErrorKind.NOT_FOUND:
            return (
                f"No iglootools workspace: neither {error.start} nor any directory "
                f"above it holds a {SENTINEL} directory, and "
                f"${ENVIRONMENT_VARIABLE} is not set.\n{mark}\n{override}"
            )
        case WorkspaceErrorKind.RELATIVE:
            return (
                f"${ENVIRONMENT_VARIABLE} is {error.configured!r}, a relative path. "
                f"Set it to an absolute one, or unset it to use the {SENTINEL} "
                f"directory:\n  export {ENVIRONMENT_VARIABLE}={suggested}\n{mark}"
            )
        case WorkspaceErrorKind.NOT_A_DIRECTORY:
            return (
                f"${ENVIRONMENT_VARIABLE} is {error.configured!r}, which is not a "
                f"directory. Point it at the workspace, or unset it to use the "
                f"{SENTINEL} directory.\n{mark}"
            )
