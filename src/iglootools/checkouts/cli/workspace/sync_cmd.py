"""The `iglootools workspace checkouts sync` command, and printing what a sync did."""

from typing import Annotated

import typer

from iglootools.checkouts import fromrelease
from iglootools.checkouts.cli import adoptrelease
from iglootools.checkouts.cli.options import (
    ADOPT_COMMON_OPTION,
    FORCE_OPTION,
    SKIP_INSTALL_OPTION,
    SKIP_PLUGINS_OPTION,
    VERBOSE_OPTION,
)
from iglootools.checkouts.cli.syncreport import bring_plugins_up_to_date, print_sync
from iglootools.checkouts.cli.workspace.clone_cmd import clone_all
from iglootools.checkouts.cliwiring.setup import print_setup, set_up_workspace
from iglootools.checkouts.sync import syncing
from iglootools.cliwiring.console import progress, warn
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, tool_runner
from iglootools.foundation import parallel
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.repo import clone
from iglootools.services.github.repositories import (
    DEFAULT_MAX_AGE,
)
from iglootools.tools.claude.pluginsync import model
from iglootools.workspace import repositories
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session
from iglootools.workspace.location import SENTINEL

WORKSPACE_PROJECT = "(workspace)"
"""
The workspace's name among the projects whose plugins sync installs: no repository
can have it, since GitHub allows no parenthesis in a name.
"""


def sync_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    skip_plugins: Annotated[bool, SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, FORCE_OPTION] = False,
    adopt_common: Annotated[bool, ADOPT_COMMON_OPTION] = False,
    verbose: Annotated[bool, VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Bring every checkout in line with GitHub, and report what needs a person.

    First writes the workspace's own mise.toml, pyproject.toml and .claude/settings.json
    for common's newest release, replacing any edit made to them, and installs its
    iglootools when they changed: a personal setting goes in
    .claude/settings.local.json.

    Clones and fetches as `clone` does. Then, in each checkout: switches to the default
    branch from any branch, warning when the branch it leaves has not merged, which is
    kept; leaves one with uncommitted changes where it is, unless --force, which stashes
    them first and says how to get them back; fast-forwards it where safe and checks it
    matches origin's, and deletes every branch whose latest pull request merged, on
    GitHub and locally, as `repo checkouts prune-branches` does; a local branch with
    commits the default branch lacks is kept; and runs mise install and mise deps
    install, so its tools and dependencies match what it now pins (--skip-install leaves
    them); and warns when its pins on common are behind the newest release, or wrong,
    which it leaves unless --adopt-common, which adopts that release once every checkout
    is fetched, with the release's own iglootools. Then installs or updates, at project
    scope, every Claude Code plugin each project and the workspace itself enable. Marks
    each repository, with its warnings and problems; with --verbose, also what was done,
    the branches kept and the other worktrees. Fails if there was any problem.
    """
    ensure(ctx, requirements.COMMON if adopt_common else requirements.WORKSPACE_MISE)
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    if not (session.workspace / SENTINEL).is_dir():
        warn(
            f"{session.workspace} is not set up as a workspace: run `iglootools "
            "workspace checkouts init` there first.",
        )
        raise typer.Exit(2)
    setup = set_up_workspace(
        session.workspace,
        session.github,
        version=None,
        dry_run=dry_run,
    )
    cloned = clone_all(
        session.workspace,
        session.repositories,
        fetch=True,
        dry_run=dry_run,
    )
    adopted = (
        not adopt_common
        or setup.release is None
        or adoptrelease.adopt_from_release(
            fromrelease.Scope.WORKSPACE,
            session.workspace,
            setup.release,
            dry_run=dry_run,
        )
    )
    present = [
        repository
        for repository, result in zip(session.repositories, cloned, strict=True)
        if result.action != clone.CloneAction.FAILED
        and clone.is_checkout(repositories.checkout_path(session.workspace, repository))
    ]
    with progress("Syncing", [r.name for r in present]) as done:
        synced = parallel.each(
            present,
            lambda repository: syncing.sync_one(
                repositories.checkout_path(session.workspace, repository),
                repository,
                session.github,
                force=force,
                dry_run=dry_run,
                install=not skip_install,
                newest_common=setup.release,
                tools=tool_runner(),
            ),
            on_done=lambda repository, _: done(repository.name),
        )
    plugin_sync = (
        model.PluginSync([], [])
        if skip_plugins
        else bring_plugins_up_to_date(
            [
                (WORKSPACE_PROJECT, session.workspace),
                *(
                    (r.name, repositories.checkout_path(session.workspace, r))
                    for r in present
                ),
            ],
            session.workspace,
            dry_run=dry_run,
        )
    )
    print_setup(setup, dry_run=dry_run, verbose=verbose)
    ok = print_sync(
        cloned,
        synced,
        plugin_sync,
        verbose=verbose,
        dry_run=dry_run,
        setup_problems=len(setup.problems),
        setup_done=bool(setup.done),
    )
    if not ok or not adopted:
        raise typer.Exit(1)
