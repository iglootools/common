"""
Bring the Claude Code plugins each project enables up to date, at project scope.

A project commits which plugins it enables, in `.claude/settings.json`, but whether
one is installed, and which version, is recorded only on the machine. Each marketplace
the plugins come from is added where the machine lacks it, from where a project declares
it under `extraKnownMarketplaces`, and refreshed otherwise; then each enabled plugin is
updated where it is installed for the project and installed where it is not. A session
in any project then loads what the project asks for, at the newest version its
marketplace serves, once Claude Code is restarted or its plugins reloaded there.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Any

from iglootools.common.plugin import (
    PROJECT_PLUGINS,
    PluginError,
    PluginFailureKind,
    declared_marketplaces,
    enabled_plugins,
)
from iglootools.github.client import Run, capture


class PluginAction(StrEnum):
    """What a project's plugin needed: an update, or a first install."""

    UPDATE = "update"
    INSTALL = "install"


class PluginStepProblemKind(StrEnum):
    """Why one plugin of one project did not end up installed and enabled."""

    COMMAND_FAILED = "command-failed"
    NOT_LISTED = "not-listed"
    NOT_ENABLED = "not-enabled"


@dataclass(frozen=True)
class PluginStepProblem:
    """
    Why one plugin did not end up installed and enabled.

    *output* is what `claude plugin <action>` printed when it failed.
    """

    kind: PluginStepProblemKind
    output: str = ""


@dataclass(frozen=True)
class PluginStep:
    """
    One plugin of one project: what it needed, the version it ended on, any failure.

    *version* is None in a dry run, or when it could not be read back. *problem* is
    why the plugin is not installed and enabled, or the error that kept its project's
    installs from being listed.
    """

    project: str
    plugin: str
    action: PluginAction
    version: str | None = None
    problem: PluginStepProblem | PluginError | None = None


class PluginSyncProblemKind(StrEnum):
    """What went wrong in syncing the plugins, beyond any one plugin."""

    NO_CLAUDE = "no-claude"
    UNREADABLE_SETTINGS = "unreadable-settings"
    UNDECLARED_MARKETPLACE = "undeclared-marketplace"
    MARKETPLACE_NOT_ADDED = "marketplace-not-added"
    MARKETPLACE_NOT_REFRESHED = "marketplace-not-refreshed"


@dataclass(frozen=True)
class PluginSyncProblem:
    """
    What went wrong beyond any one plugin, with the fields its kind uses.

    *name* is the project whose settings could not be read, with the *error*, or the
    marketplace concerned; *output* is what a failed `claude plugin marketplace`
    printed.
    """

    kind: PluginSyncProblemKind
    name: str = ""
    output: str = ""
    error: PluginError | None = None


@dataclass(frozen=True)
class PluginSync:
    """
    What syncing the plugins did, or would do in a dry run, and the *plan* it followed.

    Every project's plugin steps, the problems no single plugin has, and the
    marketplaces added. *user_scoped* lists the plugins installed at user scope that
    each project should install for itself: against the conventions, but breaking
    nothing.
    """

    steps: list[PluginStep]
    problems: list[PluginSyncProblem | PluginError]
    added: list[str] = field(default_factory=list[str])
    user_scoped: list[str] = field(default_factory=list[str])
    plan: PluginPlan | None = None


type Installs = dict[tuple[str, Path], str]
"""The version installed for each (plugin, project directory), at project scope."""


@dataclass(frozen=True)
class PluginFacts:
    """
    What syncing the plugins reads before it decides anything.

    *projects* names the projects in order. *enabled* lists the plugins each readable
    project enables, and *installed* those installed for it at project scope, by
    project name; *unreadable* is each project whose settings could not be read.
    *known* are the marketplaces this machine has, *declared* where the projects say
    each one is, and *user_scoped* the project plugins installed at user scope.
    """

    projects: list[str]
    enabled: dict[str, list[str]]
    installed: dict[str, set[str]]
    unreadable: list[PluginSyncProblem]
    known: set[str]
    declared: dict[str, str]
    user_scoped: list[str]


@dataclass(frozen=True)
class PluginPlan:
    """
    What syncing the plugins will do, decided before it runs anything.

    *to_add* maps each marketplace to add to its declared source, and *to_refresh*
    lists the ones to refresh. *steps* are every project's plugins to update or
    install, in turn. *problems* are what the plan found and leaves alone, and
    *user_scoped* the plugins installed at user scope.
    """

    to_add: dict[str, str]
    to_refresh: list[str]
    steps: list[PluginStep]
    problems: list[PluginSyncProblem]
    user_scoped: list[str]


def sync_plugins(
    projects: Sequence[tuple[str, Path]],
    directory: Path,
    *,
    dry_run: bool,
    run: Run = capture,
) -> PluginSync:
    """
    Update or install every plugin each of *projects* enables, one project at a time.

    First adds each marketplace the plugins need that the machine lacks, from where a
    project declares it, and refreshes the others. One project at a time, since Claude
    Code keeps a single list of installs for every project. The commands that concern
    no single project run in *directory*. A dry run returns the plan, having only read.
    Raises PluginError when `claude` cannot list what is installed.
    """
    planned = plan_plugins(read_plugin_facts(projects, directory, run=run))
    if dry_run:
        return PluginSync(
            steps=planned.steps,
            problems=[*planned.problems],
            added=list(planned.to_add),
            user_scoped=planned.user_scoped,
            plan=planned,
        )
    return carry_out(planned, projects, directory, run=run)


def read_plugin_facts(
    projects: Sequence[tuple[str, Path]],
    directory: Path,
    *,
    run: Run = capture,
) -> PluginFacts:
    """
    Read the projects' settings, and ask `claude` in *directory* what is there.

    Changes nothing. Raises PluginError when `claude` cannot list the marketplaces or
    the plugins.
    """
    enabled, unreadable = _read_enabled(projects)
    known = known_marketplaces(directory, run=run)
    listing = _list(directory, run=run)
    installs = _project_installs(listing)
    return PluginFacts(
        projects=[name for name, _ in projects],
        enabled=enabled,
        installed={
            name: {plugin for plugin, where in installs if where == path.resolve()}
            for name, path in projects
        },
        unreadable=unreadable,
        known=known,
        declared=_declared(projects),
        user_scoped=user_scoped(listing, PROJECT_PLUGINS),
    )


def plan_plugins(facts: PluginFacts) -> PluginPlan:
    """
    Decide which marketplaces to add or refresh, and which plugins to update or install.

    A marketplace the plugins need is added where the machine lacks it and a project
    declares it, refreshed where the machine has it, and a problem otherwise. A plugin
    is updated where it is installed for its project, and installed where it is not.
    """
    needed = sorted(
        {plugin.split("@", 1)[-1] for ids in facts.enabled.values() for plugin in ids},
    )
    missing = [name for name in needed if name not in facts.known]
    return PluginPlan(
        to_add={
            name: facts.declared[name] for name in missing if name in facts.declared
        },
        to_refresh=[name for name in needed if name in facts.known],
        steps=[
            PluginStep(
                name,
                plugin,
                PluginAction.UPDATE
                if plugin in facts.installed.get(name, set())
                else PluginAction.INSTALL,
            )
            for name in facts.projects
            for plugin in facts.enabled.get(name, [])
        ],
        problems=[
            *facts.unreadable,
            *(
                PluginSyncProblem(PluginSyncProblemKind.UNDECLARED_MARKETPLACE, name)
                for name in missing
                if name not in facts.declared
            ),
        ],
        user_scoped=facts.user_scoped,
    )


def carry_out(
    planned: PluginPlan,
    projects: Sequence[tuple[str, Path]],
    directory: Path,
    *,
    run: Run = capture,
) -> PluginSync:
    """
    Add and refresh the marketplaces, then update or install each plugin, as planned.

    Then reads back, from inside each project, the version each plugin ended on and
    that it is on. Returns the plan with what came of each step: a failure is a
    problem of the result, never an exception.
    """
    # The marketplaces first: a plugin installs from one.
    marketplace_problems = [
        *_marketplace_command(
            list(planned.to_add),
            PluginSyncProblemKind.MARKETPLACE_NOT_ADDED,
            planned.to_add,
            directory,
            run=run,
        ),
        *_marketplace_command(
            planned.to_refresh,
            PluginSyncProblemKind.MARKETPLACE_NOT_REFRESHED,
            {},
            directory,
            run=run,
        ),
    ]
    paths = dict(projects)
    steps = [
        _carry_out_step(step, paths[step.project], run=run) for step in planned.steps
    ]
    return PluginSync(
        steps=_confirm(steps, projects, run=run),
        problems=[*planned.problems, *marketplace_problems],
        added=list(planned.to_add),
        user_scoped=planned.user_scoped,
        plan=planned,
    )


def _confirm(
    steps: Sequence[PluginStep],
    projects: Sequence[tuple[str, Path]],
    *,
    run: Run,
) -> list[PluginStep]:
    """
    Read back, from inside each project, the version of each plugin and that it is on.

    Claude Code says whether a plugin is enabled for the directory it is asked in, so
    each project is asked in its own: a plugin installed but turned off there, as a
    personal `.claude/settings.local.json` can, is a problem of its step.
    """
    names = {step.project for step in steps if step.problem is None}
    listed = {
        name: _active_or_problem(path, run=run)
        for name, path in projects
        if name in names
    }
    return [
        step if step.problem is not None else _confirmed(step, listed[step.project])
        for step in steps
    ]


def _active_or_problem(
    path: Path,
    *,
    run: Run,
) -> dict[str, tuple[str, bool]] | PluginError:
    try:
        return active_in(path, run=run)
    except PluginError as error:
        return error


def _confirmed(
    step: PluginStep,
    listed: dict[str, tuple[str, bool]] | PluginError,
) -> PluginStep:
    if isinstance(listed, PluginError):
        return replace(step, problem=listed)
    match listed.get(step.plugin):
        case None:
            return replace(
                step,
                problem=PluginStepProblem(PluginStepProblemKind.NOT_LISTED),
            )
        case (version, False):
            return replace(
                step,
                version=version,
                problem=PluginStepProblem(PluginStepProblemKind.NOT_ENABLED),
            )
        case (version, True):
            return replace(step, version=version)


def known_marketplaces(directory: Path, *, run: Run = capture) -> set[str]:
    """
    Return the names of the marketplaces this machine knows.

    Raises PluginError when `claude plugin marketplace list --json` fails or prints
    no JSON list.
    """
    entries = _run_json(
        ["claude", "plugin", "marketplace", "list", "--json"],
        directory,
        run=run,
    )
    return {str(entry["name"]) for entry in entries}


def _declared(projects: Sequence[tuple[str, Path]]) -> dict[str, str]:
    """Merge the marketplaces every readable project declares, by name."""
    return {
        name: source
        for _, path in projects
        for declared in [_declared_or_none(path)]
        if declared is not None
        for name, source in declared.items()
    }


def _declared_or_none(path: Path) -> dict[str, str] | None:
    try:
        return declared_marketplaces(path)
    except PluginError:
        return None  # _read_enabled reports the unreadable file


def _marketplace_command(
    names: Sequence[str],
    failure: PluginSyncProblemKind,
    sources: dict[str, str],
    directory: Path,
    *,
    run: Run,
) -> list[PluginSyncProblem]:
    """
    Add or refresh each of *names*; a problem of kind *failure* per failure.

    Runs `claude plugin marketplace add` with each one's declared source from
    *sources* for MARKETPLACE_NOT_ADDED, `update` with its name otherwise.
    """
    verb = "add" if failure == PluginSyncProblemKind.MARKETPLACE_NOT_ADDED else "update"
    results = [
        (
            name,
            run(
                ["claude", "plugin", "marketplace", verb, sources.get(name, name)],
                directory,
            ),
        )
        for name in names
    ]
    return [
        PluginSyncProblem(failure, name, _output(result.stderr, result.stdout))
        for name, result in results
        if result.returncode != 0
    ]


def _read_enabled(
    projects: Sequence[tuple[str, Path]],
) -> tuple[dict[str, list[str]], list[PluginSyncProblem]]:
    """Return each project's enabled plugins, and a problem for each unreadable file."""
    read = {name: _enabled_or_problem(path) for name, path in projects}
    return (
        {name: found for name, found in read.items() if isinstance(found, list)},
        [
            PluginSyncProblem(
                PluginSyncProblemKind.UNREADABLE_SETTINGS,
                name,
                error=found,
            )
            for name, found in read.items()
            if isinstance(found, PluginError)
        ],
    )


def _enabled_or_problem(path: Path) -> list[str] | PluginError:
    try:
        return enabled_plugins(path)
    except PluginError as error:
        return error


def installed(directory: Path, *, run: Run = capture) -> Installs:
    """
    Return every plugin installed at project scope, by plugin and project directory.

    Raises PluginError when `claude plugin list --json` fails or prints no JSON list.
    """
    return _project_installs(_list(directory, run=run))


def _project_installs(listing: Sequence[dict[str, Any]]) -> Installs:
    return {
        (str(entry["id"]), Path(entry["projectPath"]).resolve()): str(
            entry.get("version"),
        )
        for entry in listing
        if entry.get("scope") == "project" and entry.get("projectPath")
    }


def user_scoped(
    listing: Sequence[dict[str, Any]],
    plugins: Sequence[str],
) -> list[str]:
    """Return those of *plugins* `claude plugin list --json` shows at user scope."""
    return sorted(
        {
            str(entry["id"])
            for entry in listing
            if entry.get("scope") == "user" and entry.get("id") in plugins
        },
    )


def active_in(path: Path, *, run: Run = capture) -> dict[str, tuple[str, bool]]:
    """
    Map each plugin installed for the project at *path* to its version and whether on.

    Asked from inside the project, where Claude Code computes whether each is enabled.
    Raises PluginError as installed() does.
    """
    here = path.resolve()
    return {
        str(entry["id"]): (str(entry.get("version")), entry.get("enabled") is True)
        for entry in _list(path, run=run)
        if entry.get("scope") == "project"
        and entry.get("projectPath")
        and Path(entry["projectPath"]).resolve() == here
    }


def _list(directory: Path, *, run: Run) -> list[dict[str, Any]]:
    """Return what `claude plugin list --json` prints, run in *directory*."""
    return _run_json(["claude", "plugin", "list", "--json"], directory, run=run)


def _run_json(
    command: list[str],
    directory: Path,
    *,
    run: Run,
) -> list[dict[str, Any]]:
    """Run *command* in *directory*; return the JSON list it prints, or raise."""
    result = run(command, directory)
    if result.returncode != 0:
        raise PluginError(
            PluginFailureKind.COMMAND_FAILED,
            command=command,
            output=_output(result.stderr, result.stdout),
        )
    try:
        entries = json.loads(result.stdout)
    except ValueError as error:
        raise PluginError(
            PluginFailureKind.INVALID_OUTPUT,
            command=command,
            output=str(error),
        ) from error
    return list(entries)


def _carry_out_step(step: PluginStep, path: Path, *, run: Run) -> PluginStep:
    """Run `claude plugin <action>` for *step* in its project at *path*."""
    command = ["claude", "plugin", str(step.action), step.plugin, "--scope", "project"]
    result = run(command, path)
    if result.returncode != 0:
        return replace(
            step,
            problem=PluginStepProblem(
                PluginStepProblemKind.COMMAND_FAILED,
                _output(result.stderr, result.stdout),
            ),
        )
    return step


def _output(stderr: str, stdout: str) -> str:
    return (stderr or stdout).strip()
