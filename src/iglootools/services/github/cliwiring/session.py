"""The GitHub repository and client a command works with."""

import os
import threading
from datetime import UTC, datetime

import typer

from iglootools.cliwiring.console import Mark, marked, warn
from iglootools.cliwiring.invocation import invocation
from iglootools.foundation import parallel
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
    Repository,
    origin_repository,
    parse_slug,
    resolve_token,
)
from iglootools.services.github.output import format_rate_limit_wait
from iglootools.services.github.ratelimit import RateLimitPause

REPO_OPTION = typer.Option(
    "--repo",
    help="owner/name of the repository; default: the origin remote.",
)


def _repository(ctx: typer.Context, slug: str | None) -> Repository:
    if slug is not None:
        match parse_slug(slug):
            case None:
                warn(f"--repo takes owner/name, not {slug!r}.")
                raise typer.Exit(2)
            case repository:
                return repository
    try:
        return origin_repository(invocation(ctx).root)
    except GitHubError as error:
        warn(f"{error.detail}.")
        raise typer.Exit(2) from None


def github_session(
    ctx: typer.Context,
    slug: str | None,
    *,
    pause: RateLimitPause | None = None,
) -> tuple[Repository, GitHub]:
    """
    Return the repository to work on and an authenticated client.

    Exits 2, saying why, when either cannot be had. *pause* is github_client's.
    """
    return _repository(ctx, slug), github_client(ctx, pause=pause)


def github_client(
    ctx: typer.Context,
    *,
    pause: RateLimitPause | None = None,
) -> GitHub:
    """
    Return a GitHub client with the user's token; exit 2 when there is none.

    With *pause*, it waits for GitHub's rate limit to reset instead of failing.
    """
    try:
        github = GitHub(resolve_token(invocation(ctx).root, environ=os.environ))
    except GitHubError as error:
        warn(f"No GitHub token: {error.detail}.")
        raise typer.Exit(2) from None
    return github if pause is None else pause.client(github)


def rate_limit_pause(stop: threading.Event) -> RateLimitPause:
    """
    Return a pause that says on stderr how long it waits for GitHub's rate limit.

    Setting *stop* ends the wait with parallel.CancelledError.
    """
    return RateLimitPause(
        now=lambda: datetime.now(UTC),
        sleep=parallel.interruptible_sleep(stop),
        report=lambda wait: warn(marked(Mark.WARNING, format_rate_limit_wait(wait))),
    )
