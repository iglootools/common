"""The `iglootools repo prune-branches` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.claude import plugins
from iglootools.cliwiring import (
    rules_epilog,
    spinning,
)
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository
from iglootools.workspace import toolchain
from iglootools.workspace.cli import (
    options as workspace_options,
    prune_branches_cmd as workspace_prune,
    sync_cmd as workspace_sync,
)


@app.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))
def prune_branches_cmd(
    ctx: typer.Context,
    *,
    verbose: Annotated[bool, workspace_options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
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
        pruned = workspace_prune.prune_checkout(
            root,
            repository,
            github,
            dry_run=dry_run,
        )
    if not workspace_sync.print_sync(
        toolchain.SetupResult(),
        [],
        [pruned],
        plugins.PluginSync([], []),
        verbose=verbose,
        dry_run=dry_run,
        did="pruned",
    ):
        raise typer.Exit(1)
