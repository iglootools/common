"""What the commands that wait on one pull request's checks share."""

import typer

from iglootools.cliwiring.invocation import invocation
from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests import pulls
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
    Repository,
    origin_repository,
)
from iglootools.tools.git import local

PULL_ARGUMENT = typer.Argument(help="Number of the pull request.", min=1)
TIMEOUT_OPTION = typer.Option(help="Give up after this many seconds.", min=1)


def is_origin(ctx: typer.Context, repository: Repository) -> bool:
    """Whether the checkout under --root is a clone of *repository*."""
    try:
        return origin_repository(invocation(ctx).root) == repository
    except GitHubError:
        return False


def pushed_head(
    ctx: typer.Context,
    github: GitHub,
    repository: Repository,
    pr: int,
) -> CommitSha | None:
    """Return the commit this clone last pushed to *pr*'s branch; None from another."""
    if not is_origin(ctx, repository):
        return None
    branch = pulls.fetch_pull(github, repository, pr).head_ref
    return local.resolve_pushed_head(invocation(ctx).root, branch)
