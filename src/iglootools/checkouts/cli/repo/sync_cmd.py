"""The `iglootools repo checkouts sync` command."""

from dataclasses import replace
from typing import Annotated

import typer

from iglootools.checkouts import fromrelease
from iglootools.checkouts.cli import adoptrelease, options, syncreport
from iglootools.checkouts.sync import syncing
from iglootools.cliwiring.console import spinning
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, tool_runner
from iglootools.commonpins import commonreleases
from iglootools.foundation.versions import Version
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.repo import clone
from iglootools.repo.cliwiring import this_repository
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.tools.claude.pluginsync import model


def sync_cmd(
    ctx: typer.Context,
    *,
    skip_plugins: Annotated[bool, options.SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, options.SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, options.FORCE_OPTION] = False,
    adopt_common: Annotated[bool, options.ADOPT_COMMON_OPTION] = False,
    verbose: Annotated[bool, options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Bring this checkout in line with GitHub, as the workspace command does for each.

    Fetches, then switches to the default branch from any branch, warning when the
    branch it leaves has not merged, which is kept; leaves a checkout with uncommitted
    changes where it is, unless --force, which stashes them first and says how to get
    them back; fast-forwards it where safe and checks it matches origin's; deletes every
    branch whose latest pull request merged, on GitHub and locally, and the worktrees
    Claude Code's agents left, as `repo checkouts prune-branches` does; a local branch
    with commits the default branch lacks is kept; runs mise install and mise deps
    install, so its tools and dependencies match what it now pins (--skip-install leaves
    them); and installs or updates the Claude Code plugins the project enables. Warns
    when the pins on common are behind the newest release, or wrong, which it leaves
    unless --adopt-common, which first adopts that release, with the release's own
    iglootools. Marks the repository, with its warnings and problems; with --verbose,
    also what was done, the branches kept and the other worktrees. Fails if there was
    any problem.
    """
    ensure(ctx, requirements.COMMON if adopt_common else requirements.WORKSPACE_MISE)
    github, repository, root = this_repository(ctx)
    with spinning(f"Fetching {repository.name}"):
        fetched = None if dry_run else clone.fetch_origin(root)
        newest, unread = _newest_common(github)
    adopted = (
        not adopt_common
        or newest is None
        or fetched is not None
        or repository.repository == commonreleases.COMMON
        or adoptrelease.adopt_from_release(
            fromrelease.Scope.REPO,
            root,
            newest,
            dry_run=dry_run,
        )
    )
    with spinning(f"Syncing {repository.name}"):
        synced = (
            []
            if fetched
            else [
                syncing.sync_one(
                    root,
                    repository,
                    github,
                    force=force,
                    dry_run=dry_run,
                    install=not skip_install,
                    newest_common=newest,
                    tools=tool_runner(),
                ),
            ]
        )
    if unread:
        synced = [replace(r, problems=[*r.problems, unread]) for r in synced]
    cloned = [
        clone.CloneResult(
            repository.name,
            clone.CloneAction.FAILED if fetched else clone.CloneAction.FETCHED,
            fetched,
        ),
    ]
    plugin_sync = (
        model.PluginSync([], [])
        if skip_plugins
        else syncreport.bring_plugins_up_to_date(
            [(repository.name, root)],
            root,
            dry_run=dry_run,
        )
    )
    ok = syncreport.print_sync(
        cloned,
        synced,
        plugin_sync,
        verbose=verbose,
        dry_run=dry_run,
    )
    if not ok or not adopted:
        raise typer.Exit(1)


def _newest_common(github: GitHub) -> tuple[Version | None, GitHubError | None]:
    """Return common's newest release, or the error that kept it from being read."""
    try:
        return commonreleases.latest_release(github), None
    except GitHubError as error:
        return None, error
