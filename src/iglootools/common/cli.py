"""The `iglootools common` commands, for common itself, and what adopting it shares."""

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from typer.core import TyperArgument, TyperCommand, TyperGroup

from iglootools.cliwiring import (
    ensure,
    github_session,
    invocation,
    say,
    warn,
)
from iglootools.common import (
    indexes,
    output,
    pins,
    plugin,
    release as releasing,
    sharing,
    usage,
)
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.github.local import GitStepError
from iglootools.preflight import requirements
from iglootools.workspace import output as workspace_output, plugins

app = typer.Typer(
    help="Maintain a project's link to iglootools/common.",
    no_args_is_help=True,
)

VERSION_ARGUMENT = typer.Argument(help="The release, as X.Y.Z.")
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
) -> str:
    """
    Return the release to adopt: *version*, or common's newest with --latest.

    Exits 2 unless exactly one of them is given, and 1 when common has no release.
    """
    match version, latest:
        case None, True:
            try:
                newest = pins.latest_release(github)
            except GitHubError as error:
                warn(error.detail)
                raise typer.Exit(1) from None
            if newest is None:
                warn(f"{pins.COMMON.slug} has no release to adopt.")
                raise typer.Exit(1)
            say(f"Adopting the newest release of {pins.COMMON.slug}: {newest}.")
            return newest
        case str() as named, False:
            return _version(named)
        case _:
            warn("Give the release to adopt as X.Y.Z, or pass --latest; not both.")
            raise typer.Exit(2)


def _version(version: str) -> str:
    if not pins.VERSION.match(version):
        warn(f"Give the version as X.Y.Z, not {version!r}.")
        raise typer.Exit(2)
    return version


@app.command("release")
def release(
    ctx: typer.Context,
    version: Annotated[str, VERSION_ARGUMENT],
    *,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Say what it would do, and stop."),
    ] = False,
) -> None:
    """
    Cut a release of iglootools/common: bump, merge once green, tag both ways.

    Opens a pull request bumping .claude-plugin/plugin.json, merges it once every check
    has passed, then tags the merge commit with `claude plugin tag` (iglootools--vX.Y.Z)
    and the plain vX.Y.Z projects pin by, and checks both name the same commit.

    Runs from any checkout of common, which it never switches: the bump and the tags are
    made in temporary worktrees started from GitHub's default branch, so it works while
    another worktree holds that branch. Afterwards, the checkout's default branch is
    fast-forwarded where that is safe.

    Plans from what GitHub already has: a release that stopped half way is resumed
    (tags only), one that is complete changes nothing, and tags that disagree with
    plugin.json are refused.
    """
    ensure(ctx, requirements.COMMON)
    root = invocation(ctx).root
    repository, github = github_session(ctx, None)
    if repository != pins.COMMON:
        warn(f"Releases are cut in {pins.COMMON.slug}, not {repository.slug}.")
        raise typer.Exit(2)
    found = _release_plan_or_exit(github, repository, version)
    if not found.stages:
        said = output.format_release_plan(found)
        say(f"{said[0].upper()}{said[1:]}: nothing to do.")
        return
    if dry_run:
        for line in output.format_release_steps(found):
            say(f"[dry-run] {line}")
        return
    try:
        outcome = releasing.release(
            root,
            github,
            repository,
            version,
            found,
            report=lambda event: say(output.format_release_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
        )
    except (
        GitHubError,
        GitStepError,
        releasing.VersionFieldError,
        releasing.WrongRepositoryError,
        releasing.TagMismatchError,
    ) as error:
        warn(f"{repository.slug}: {output.format_release_failure(error)}")
        raise typer.Exit(1) from None
    where = f"#{outcome.pull_number}" if outcome.pull_number is not None else ""
    if not outcome.released:
        said = output.format_release_outcome(outcome, version)
        warn(f"{repository.slug}{where}: not released, {said}.")
        raise typer.Exit(1)
    say(f"{repository.slug}{where}: {output.format_release_outcome(outcome, version)}.")


def _release_plan_or_exit(
    github: GitHub,
    repository: Repository,
    version: str,
) -> releasing.Plan:
    """Return the release's plan, or exit when it cannot be read or must not go on."""
    try:
        found = releasing.plan_from_github(github, version)
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None
    if found.refused:
        said = output.format_release_plan(found)
        warn(f"{said[0].upper()}{said[1:]}.")
        raise typer.Exit(2 if found.kind == releasing.PlanKind.INVALID_VERSION else 1)
    return found


@app.command("check-indexes")
def check_indexes(ctx: typer.Context) -> None:
    """
    Fail when a shared guideline is missing from its directory's index (in common only).

    Each guidelines/<dir>/README.md must link to every tracked file under its directory,
    and guidelines/README.md to every directory's README.md and every top-level
    guideline: the plugin loads the indexes into every session, not the guidelines.
    """
    ensure(ctx, (requirements.GIT,))
    root = invocation(ctx).root
    top = root / indexes.GUIDELINES_DIR / indexes.INDEX
    if not top.exists():
        warn(f"{top} not found. Run it from iglootools/common, or pass --root.")
        raise typer.Exit(2)
    unlisted = indexes.find_unlisted(root)
    for item in unlisted:
        state = (
            "does not list"
            if (root / item.index).exists()
            else "is missing; add it, listing"
        )
        warn(f"{item.index} {state} {item.entry}")
    if unlisted:
        warn(
            "Add a row for each, as guidelines/documentation/documents/guidelines.md › "
            "Register a new or renamed guideline in its directory's index describes.",
        )
        raise typer.Exit(1)
    say("Every guideline is listed in its directory's index.")


@app.command("check-plugin-shared")
def check_plugin_shared(ctx: typer.Context) -> None:
    """
    Fail when common's sessions would not load its own plugin (in common only).

    mise.toml must point CLAUDE_CODE_PLUGIN_DIRS at the checkout, so a session there
    loads every hook, skill and agent the plugin ships as the branch has them.
    .claude/settings.json must not enable the released plugin or run a plugin hook,
    and .claude/ must not hold a skill or agent named as one of the plugin's.
    """
    root = invocation(ctx).root
    if not (root / sharing.PLUGIN_HOOKS_DIR / "hooks.json").exists():
        warn(
            f"{root / sharing.PLUGIN_HOOKS_DIR / 'hooks.json'} not found. Run it from "
            "iglootools/common, or pass --root.",
        )
        raise typer.Exit(2)
    try:
        unshared = sharing.find_unshared(root)
    except sharing.SharingError as error:
        warn(f"{error.path}: {error.detail}.")
        raise typer.Exit(1) from None
    for item in unshared:
        warn(output.format_unshared(item))
    if unshared:
        warn(
            "See docs/internals.md › Load the plugin from the working tree in common's "
            "own sessions.",
        )
        raise typer.Exit(1)
    say("Common's own sessions load every hook, skill and agent of the plugin.")


@app.command("usage-table")
def usage_table_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when the table is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Regenerate the command table in guidelines/iglootools-usage.md (in common only).

    One row per command, with its arguments and the first paragraph of its help, made
    from the command line itself, so the table cannot drift from `--help`.
    """
    path = invocation(ctx).root / usage.USAGE_DOCUMENT
    if not path.exists():
        warn(f"{path} not found. Run it from iglootools/common, or pass --root.")
        raise typer.Exit(2)
    document = path.read_text(encoding="utf-8")
    table = usage.format_table(command_rows(ctx.find_root().command))
    try:
        wanted = usage.splice(document, table)
    except usage.UsageTableError as error:
        match error.kind:
            case usage.UsageTableErrorKind.MARKERS_MISSING:
                warn(
                    f"{usage.USAGE_DOCUMENT} lacks the markers the table goes between: "
                    f"add {usage.BEGIN_MARKER} and {usage.END_MARKER} where it goes.",
                )
        raise typer.Exit(1) from None
    match check, wanted == document:
        case _, True:
            say(f"The command table in {usage.USAGE_DOCUMENT} is up to date.")
        case True, False:
            warn(
                f"The command table in {usage.USAGE_DOCUMENT} is out of date. "
                "Run `mise run usage-table` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            path.write_text(wanted, encoding="utf-8")
            say(f"Updated the command table in {usage.USAGE_DOCUMENT}.")


def command_rows(
    command: object,
    words: tuple[str, ...] = (),
) -> list[usage.CommandRow]:
    """
    Return a row for every visible command under *command*, a Typer group or command.

    *words* is the path that leads to *command*. Raises TypeError for anything Typer
    did not build, which the table could not describe.
    """
    match command:
        case TyperGroup():
            return [
                row
                for name, sub in sorted(command.commands.items())
                if not sub.hidden
                for row in command_rows(sub, (*words, name))
            ]
        case TyperCommand():
            arguments = tuple(
                f"<{param.name}>" if param.required else f"[<{param.name}>]"
                for param in command.params
                if isinstance(param, TyperArgument)
            )
            return [
                usage.CommandRow(
                    (*words, *arguments),
                    usage.summary_of(command.help or ""),
                ),
            ]
        case _:
            message = f"not a Typer command: {command!r}"
            raise TypeError(message)


def update_plugins(projects: Sequence[tuple[str, Path]], version: str) -> bool:
    """
    Bring the plugins each project enables up to date; tell whether nothing failed.

    As workspace sync does: each marketplace refreshed once, then every enabled plugin
    updated, or installed where it is missing, one project at a time. The iglootools
    plugin is then checked against the adopted *version*.
    """
    if not projects:
        return True
    try:
        synced = plugins.sync_plugins(projects, projects[0][1], dry_run=False)
    except plugin.PluginError as error:
        detail = workspace_output.format_plugin_error(error)
        warn(f"Claude Code plugins not updated anywhere: {detail}")
        return False
    for name in synced.added:
        say(f"Added the Claude Code marketplace {name}.")
    for problem in map(workspace_output.format_plugin_sync_problem, synced.problems):
        warn(f"Claude Code plugins: {problem}")
    for user_scoped in synced.user_scoped:
        warn(f"Claude Code plugins: {workspace_output.format_user_scoped(user_scoped)}")
    reported = [_report_plugin_step(step, version) for step in synced.steps]
    return not synced.problems and all(reported)


def _report_plugin_step(step: plugins.PluginStep, version: str) -> bool:
    """Say where one project's plugin ended up; tell whether that is fine."""
    name = step.project
    if step.problem is not None:
        problem = workspace_output.format_plugin_step_problem(step, step.problem)
        warn(f"{name}: {step.plugin} not updated: {problem}")
        return False
    if step.plugin != plugin.PLUGIN:
        say(f"{name}: {step.plugin} at {step.version}.")
        return True
    result = plugin.classify_sync(step.version, version)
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
