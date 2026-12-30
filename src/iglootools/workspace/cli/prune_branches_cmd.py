"""The `iglootools workspace prune-branches` command."""

from pathlib import Path
from typing import Annotated

import typer

from iglootools import parallel, rules
from iglootools.checkout import clone, sync
from iglootools.claude import plugins
from iglootools.cliwiring import (
    progress,
    rules_epilog,
)
from iglootools.github.client import GitHub
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
    OrganizationRepository,
)
from iglootools.workspace import toolchain
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import (
    CACHE_TTL_OPTION,
    DRY_RUN_OPTION,
    REFRESH_OPTION,
    VERBOSE_OPTION,
)
from iglootools.workspace.cli.session import start_session
from iglootools.workspace.cli.sync_cmd import print_sync


@app.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))
def prune_branches_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    verbose: Annotated[bool, VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Delete every merged branch of every checkout, on GitHub and locally.

    What sync does to branches, without cloning, moving the default branch or updating
    plugins. In each checkout the workspace has: fetches, leaves a clean checkout on a
    merged branch for the default branch, removes the worktrees Claude Code's agents
    left with nothing unmerged, and deletes every branch whose latest pull request
    merged; a local branch with commits the default branch lacks is kept. Marks each
    repository, with its warnings and problems; with --verbose, also what was deleted
    and the branches kept. Fails if there was any problem.
    """
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    present = [
        repository
        for repository in session.repositories
        if clone.is_checkout(clone.checkout_path(session.workspace, repository))
    ]
    with progress("Pruning", [r.name for r in present]) as done:
        pruned = parallel.each(
            present,
            lambda repository: prune_checkout(
                clone.checkout_path(session.workspace, repository),
                repository,
                session.github,
                dry_run=dry_run,
            ),
            on_done=lambda repository, _: done(repository.name),
        )
    if not print_sync(
        toolchain.SetupResult(),
        [],
        pruned,
        plugins.PluginSync([], []),
        verbose=verbose,
        dry_run=dry_run,
        did="pruned",
    ):
        raise typer.Exit(1)


def prune_checkout(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    dry_run: bool,
) -> sync.SyncResult:
    """Fetch the checkout at *path*, unless *dry_run*, then prune its merged ones."""
    fetched = None if dry_run else clone.fetch_origin(path)
    if fetched:
        return sync.SyncResult(repository.name, problems=[fetched])
    return sync.prune_one(path, repository, github, dry_run=dry_run)
