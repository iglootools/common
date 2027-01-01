"""The `iglootools repo checkouts prune-branches` command."""

from typing import Annotated

import typer

from iglootools.checkouts.cli import options, syncreport
from iglootools.checkouts.sync import syncing
from iglootools.cliwiring.console import spinning
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.repo.cliwiring import this_repository
from iglootools.tools.claude.pluginsync import model


def prune_branches_cmd(
    ctx: typer.Context,
    *,
    verbose: Annotated[bool, options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Delete every merged branch of this repository, on GitHub and locally.

    As `workspace checkouts prune-branches` does for every one, and as `repo checkouts
    sync` does besides moving the default branch: fetches, leaves a clean checkout on a
    merged branch for the default branch, removes the worktrees Claude Code's agents
    left with nothing unmerged, with their branches, and deletes every branch whose
    latest pull request merged. Keeps the default branch, protected branches, branches
    with an open pull request, branches pushed to after their pull request merged,
    branches whose latest pull request was closed without merging, any other branch that
    never had one, such as gh-pages, and a local branch with commits the default branch
    lacks. Marks the repository,
    with its warnings and problems; with --verbose, also what was deleted and the
    branches kept. Fails if there was any problem.
    """
    github, repository, root = this_repository(ctx)
    with spinning(f"Pruning {repository.name}"):
        pruned = syncing.prune_checkout(
            root,
            repository,
            github,
            dry_run=dry_run,
        )
    if not syncreport.print_sync(
        [],
        [pruned],
        model.PluginSync([], []),
        verbose=verbose,
        dry_run=dry_run,
        did="pruned",
    ):
        raise typer.Exit(1)
