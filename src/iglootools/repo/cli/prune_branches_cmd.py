"""The `iglootools repo prune-branches` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.checkout.cliwiring import options, syncreport
from iglootools.checkout.sync import syncing
from iglootools.claude.pluginsync import model
from iglootools.cliwiring.console import spinning
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository


@app.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))
def prune_branches_cmd(
    ctx: typer.Context,
    *,
    verbose: Annotated[bool, options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Delete every merged branch of this repository, on GitHub and locally.

    As workspace prune-branches does for every one, and sync does without moving the
    default branch: fetches, leaves a clean checkout on a merged branch for the default
    branch, removes the worktrees Claude Code's agents left with nothing unmerged, and
    deletes every branch whose latest pull request merged. Keeps the default branch,
    protected branches, branches with an open pull request, branches whose latest pull
    request was closed without merging, branches that never had one, such as gh-pages,
    and a local branch with commits the default branch lacks. Marks the repository,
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
