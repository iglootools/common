"""The `iglootools repo sync` command."""

import os
from typing import Annotated

import typer

from iglootools import rules
from iglootools.claude import plugins
from iglootools.cliwiring import (
    ensure,
    rules_epilog,
    spinning,
)
from iglootools.preflight import requirements
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository
from iglootools.workspace import (
    clone,
    run as workspace_run,
    sync,
    toolchain,
)
from iglootools.workspace.cli import (
    options as workspace_options,
    sync_cmd as workspace_sync,
)


@app.command("sync", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))
def sync_cmd(
    ctx: typer.Context,
    *,
    skip_plugins: Annotated[bool, workspace_options.SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, workspace_options.SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, workspace_options.FORCE_OPTION] = False,
    verbose: Annotated[bool, workspace_options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
) -> None:
    """
    Bring this checkout in line with GitHub, as workspace sync does for every one.

    Fetches, then switches to the default branch from any branch, warning when the
    branch it leaves has not merged, which is kept; leaves a checkout with uncommitted
    changes where it is, unless --force, which stashes them first and says how to get
    them back; fast-forwards it where safe and checks it matches origin's; deletes
    every branch whose latest pull request merged, on GitHub and locally; runs mise
    install and mise deps install, so its tools and dependencies match what it now pins
    (--skip-install leaves them); and installs or updates the Claude Code plugins the
    project enables.
    Marks the repository, with its warnings and problems; with --verbose, also what was
    done, the branches kept and the other worktrees. Fails if there was any problem.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    github, repository, root = this_repository(ctx)
    with spinning(f"Syncing {repository.name}"):
        fetched = None if dry_run else clone.fetch_origin(root)
        synced = (
            []
            if fetched
            else [
                sync.sync_one(
                    root,
                    repository,
                    github,
                    force=force,
                    dry_run=dry_run,
                    install=not skip_install,
                    tools=workspace_run.captured(
                        workspace_run.child_environment(os.environ),
                    ),
                ),
            ]
        )
    cloned = [
        clone.CloneResult(
            repository.name,
            clone.CloneAction.FAILED if fetched else clone.CloneAction.FETCHED,
            fetched,
        ),
    ]
    plugin_sync = (
        plugins.PluginSync([], [])
        if skip_plugins
        else workspace_sync.bring_plugins_up_to_date(
            [(repository.name, root)],
            root,
            dry_run=dry_run,
        )
    )
    if not workspace_sync.print_sync(
        toolchain.SetupResult(),
        cloned,
        synced,
        plugin_sync,
        verbose=verbose,
        dry_run=dry_run,
    ):
        raise typer.Exit(1)
