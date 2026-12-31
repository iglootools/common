"""What both adopt-common commands share: their options, the release, the plugins."""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import typer

from iglootools.adoption import fromrelease
from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.invocation import version_or_exit
from iglootools.foundation import process
from iglootools.foundation.versions import Version
from iglootools.pins import commonreleases
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.tools.claude import output as claude_output, plugin
from iglootools.tools.claude.pluginsync import model, syncing

ADOPTED_VERSION_ARGUMENT = typer.Argument(
    help="The release to adopt, as X.Y.Z; or pass --latest.",
)

LATEST_OPTION = typer.Option(
    "--latest",
    help="Adopt the newest release of common, rather than one named.",
)

SKIP_PLUGIN_OPTION = typer.Option(
    "--skip-plugin",
    help="Leave the Claude Code plugin installed for the project as it is.",
)

NO_MERGE_OPTION = typer.Option(
    "--no-merge",
    help="Open each pull request, do not merge it.",
)

KEEP_WORKTREE_OPTION = typer.Option(
    "--keep-worktree",
    help="Keep the temporary worktree when a step in it fails, to inspect.",
)

SKIP_FAST_FORWARD_OPTION = typer.Option(
    "--skip-fast-forward",
    help="Leave the checkout's default branch as it is once the pull request merges.",
)


def adopted_version_or_exit(
    github: GitHub,
    version: str | None,
    *,
    latest: bool,
) -> Version:
    """
    Return the release to adopt: *version*, or common's newest with --latest.

    Exits 2 unless exactly one of them is given, and 1 when common has no release.
    """
    match version, latest:
        case None, True:
            try:
                newest = commonreleases.latest_release(github)
            except GitHubError as error:
                warn(error.detail)
                raise typer.Exit(1) from None
            if newest is None:
                warn(f"{commonreleases.COMMON.slug} has no release to adopt.")
                raise typer.Exit(1)
            say(
                f"Adopting the newest release of {commonreleases.COMMON.slug}:"
                f" {newest}.",
            )
            return newest
        case str() as named, False:
            return version_or_exit(named)
        case _:
            warn("Give the release to adopt as X.Y.Z, or pass --latest; not both.")
            raise typer.Exit(2)


def adopt_from_release(
    scope: fromrelease.Scope,
    root: Path,
    version: Version,
    *,
    dry_run: bool,
) -> bool:
    """
    Run adopt-common at *root* from release *version*, before a sync; tell if it worked.

    Its output goes straight to the terminal, live board included.
    """
    result = subprocess.run(
        fromrelease.adopt_command(scope, root, version, dry_run=dry_run),
        cwd=root,
        env=process.child_environment(os.environ),
        check=False,
    )
    if result.returncode != 0:
        warn(f"Adopting common {version} failed; syncing what is there.")
    return result.returncode == 0


def update_plugins(projects: Sequence[tuple[str, Path]], version: Version) -> bool:
    """
    Bring the plugins each project enables up to date; tell whether nothing failed.

    As workspace sync does: each marketplace refreshed once, then every enabled plugin
    updated, or installed where it is missing, one project at a time. The iglootools
    plugin is then checked against the adopted *version*.
    """
    if not projects:
        return True
    try:
        synced = syncing.sync_plugins(projects, projects[0][1], dry_run=False)
    except plugin.PluginError as error:
        detail = claude_output.format_plugin_error(error)
        warn(f"Claude Code plugins not updated anywhere: {detail}")
        return False
    for name in synced.added:
        say(f"Added the Claude Code marketplace {name}.")
    for problem in map(claude_output.format_plugin_sync_problem, synced.problems):
        warn(f"Claude Code plugins: {problem}")
    for user_scoped in synced.user_scoped:
        warn(f"Claude Code plugins: {claude_output.format_user_scoped(user_scoped)}")
    reported = [_report_plugin_step(step, version) for step in synced.steps]
    return not synced.problems and all(reported)


def _report_plugin_step(step: model.PluginStep, version: Version) -> bool:
    """Say where one project's plugin ended up; tell whether that is fine."""
    name = step.project
    if step.problem is not None:
        problem = claude_output.format_plugin_step_problem(step, step.problem)
        warn(f"{name}: {step.plugin} not updated: {problem}")
        return False
    if step.plugin != plugin.PLUGIN:
        say(f"{name}: {step.plugin} at {step.version}.")
        return True
    result = plugin.classify_sync(step.version, str(version))
    match result.sync:
        case plugin.Sync.CURRENT:
            say(
                f"{name}: Claude Code plugin at {result.installed}; restart Claude Code"
                " there, or run /reload-plugins, to load it.",
            )
            return True
        case plugin.Sync.OTHER_VERSION:
            warn(
                f"{name}: Claude Code plugin at {result.installed}, not {version}: the"
                " marketplace serves the newest release on common's default branch.",
            )
            return True
        case plugin.Sync.NOT_INSTALLED:
            warn(
                f"{name}: the Claude Code plugin was {step.action}d, but Claude Code"
                " does not list it for the project afterwards.",
            )
            return False
