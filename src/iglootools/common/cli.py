"""The `iglootools common` commands, for common itself, and what adopting it shares."""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated

import typer
from typer.core import TyperArgument, TyperCommand, TyperGroup

from iglootools import pins, projectsettings
from iglootools.claude import plugin, plugins
from iglootools.cliwiring import (
    ensure,
    github_session,
    invocation,
    say,
    warn,
)
from iglootools.common import (
    hooks,
    indexes,
    output,
    projectskills,
    release as releasing,
)
from iglootools.docs import settingstable, usage
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.github.local import GitStepError
from iglootools.preflight import requirements
from iglootools.workspace import output as workspace_output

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


@app.command("project-hooks")
def project_hooks_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when .claude/settings.json is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Wire the plugin's hooks into common's .claude/settings.json (in common only).

    Common does not load its own plugin, so the plugin hooks it uses in its own
    sessions are wired again in .claude/settings.json: the same event, matcher and
    `if`, with each script read from ${CLAUDE_PROJECT_DIR}. Which scripts are wired is
    declared in iglootools.common.hooks, which must name every script the plugin runs.
    The file's other keys are kept.
    """
    root = invocation(ctx).root
    if not (root / hooks.PLUGIN_HOOKS).exists():
        warn(
            f"{root / hooks.PLUGIN_HOOKS} not found. Run it from iglootools/common, "
            "or pass --root.",
        )
        raise typer.Exit(2)
    try:
        settings = hooks.load_settings(root)
        generated = hooks.build_project_hooks(hooks.load_plugin_hooks(root))
    except hooks.HooksError as error:
        warn(_describe_hooks_error(error))
        raise typer.Exit(1) from None
    wanted = hooks.build_settings(settings, generated)
    match check, wanted == settings:
        case _, True:
            say(f"{hooks.PROJECT_SETTINGS} is up to date with {hooks.PLUGIN_HOOKS}.")
        case True, False:
            warn(
                f"{hooks.PROJECT_SETTINGS} is out of date with {hooks.PLUGIN_HOOKS}. "
                "Run `mise run project-hooks` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            hooks.save_settings(root, wanted)
            say(f"Updated {hooks.PROJECT_SETTINGS} from {hooks.PLUGIN_HOOKS}.")


def _describe_hooks_error(error: hooks.HooksError) -> str:
    match error.kind:
        case hooks.HooksErrorKind.UNREADABLE:
            return f"{error.path}: {error.detail}."
        case hooks.HooksErrorKind.NOT_A_SCRIPT:
            return f"{error.path}: {error.detail}; only a script can be wired."
        case hooks.HooksErrorKind.UNDECLARED_SCRIPT:
            return (
                f"{error.path} runs {error.detail}, which "
                "iglootools.common.hooks.WIRED_IN_PROJECT does not name: add it, "
                "saying whether common wires it in its own sessions."
            )


@app.command("project-skills")
def project_skills_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when a copy under .claude/ is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Copy the plugin's skills, agents and audit runbooks into .claude/ (in common only).

    Common does not load its own plugin, so its sessions get the plugin's skills and
    agents as project copies: `${CLAUDE_PLUGIN_ROOT}` becomes a path from the
    repository root, and `/iglootools:audit-pr` becomes `/audit-pr`. A copy whose
    source is gone is removed. Files common wrote by hand under .claude/ are kept.
    """
    root = invocation(ctx).root
    if not (root / projectskills.PLUGIN_SKILLS).is_dir():
        warn(
            f"{root / projectskills.PLUGIN_SKILLS} not found. Run it from "
            "iglootools/common, or pass --root.",
        )
        raise typer.Exit(2)
    try:
        copies = projectskills.plan(root, projectskills.plugin_sources(root))
    except projectskills.SkillsError as error:
        warn(_describe_skills_error(error))
        raise typer.Exit(1) from None
    pending = projectskills.changes(root, copies)
    match check, pending.any:
        case _, False:
            say("The copies under .claude/ are up to date with the plugin.")
        case True, True:
            for path in (*pending.written, *pending.removed):
                warn(f"{path} is out of date with the plugin.")
            warn("Run `mise run project-skills` to regenerate them.")
            raise typer.Exit(1)
        case False, True:
            projectskills.apply(root, copies, pending)
            for path in pending.written:
                say(f"Wrote {path}.")
            for path in pending.removed:
                say(f"Removed {path}: its source is gone.")


def _describe_skills_error(error: projectskills.SkillsError) -> str:
    match error.kind:
        case projectskills.SkillsErrorKind.LEFTOVER:
            return (
                f"{error.path} would still name {error.detail!r} in its copy, which "
                "nothing in common resolves: teach iglootools.common.projectskills "
                "to rewrite it."
            )
        case projectskills.SkillsErrorKind.TAKEN:
            return (
                f"{error.path} was written by hand, and the copy of {error.detail} "
                "would replace it: rename one of them."
            )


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
    _regenerate_section(
        invocation(ctx).root,
        usage.USAGE_DOCUMENT,
        usage.format_table(command_rows(ctx.find_root().command)),
        _Section("command table", "usage-table", usage.BEGIN_MARKER, usage.END_MARKER),
        check=check,
    )


@app.command("settings-table")
def settings_table_cmd(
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
    Regenerate the settings table in iglootools-cli.md (in common only).

    One row per [tool.iglootools] key, from the list the commands refuse any other key
    against, so the table names every setting a project can write.
    """
    _regenerate_section(
        invocation(ctx).root,
        settingstable.SETTINGS_DOCUMENT,
        settingstable.format_table(projectsettings.SETTINGS),
        _Section(
            "settings table",
            "settings-table",
            settingstable.BEGIN_MARKER,
            settingstable.END_MARKER,
        ),
        check=check,
    )


@dataclass(frozen=True)
class _Section:
    """A generated section of a document in common: what it is, and its markers."""

    name: str
    task: str
    """The mise task that regenerates it."""
    begin_marker: str
    end_marker: str


def _regenerate_section(
    root: Path,
    document_path: PurePosixPath,
    content: str,
    section: _Section,
    *,
    check: bool,
) -> None:
    """
    Write *content* over *section* of the document, or with *check* only compare.

    Exits 2 when the document is missing, and 1 when it lacks the markers, or, with
    *check*, when the section is out of date.
    """
    path = root / document_path
    if not path.exists():
        warn(f"{path} not found. Run it from iglootools/common, or pass --root.")
        raise typer.Exit(2)
    document = path.read_text(encoding="utf-8")
    try:
        wanted = usage.splice(
            document,
            content,
            begin_marker=section.begin_marker,
            end_marker=section.end_marker,
        )
    except usage.UsageTableError as error:
        match error.kind:
            case usage.UsageTableErrorKind.MARKERS_MISSING:
                warn(
                    f"{document_path} lacks the markers the {section.name} goes "
                    f"between: add {section.begin_marker} and {section.end_marker} "
                    "where it goes.",
                )
        raise typer.Exit(1) from None
    match check, wanted == document:
        case _, True:
            say(f"The {section.name} in {document_path} is up to date.")
        case True, False:
            warn(
                f"The {section.name} in {document_path} is out of date. "
                f"Run `mise run {section.task}` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            path.write_text(wanted, encoding="utf-8")
            say(f"Updated the {section.name} in {document_path}.")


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
