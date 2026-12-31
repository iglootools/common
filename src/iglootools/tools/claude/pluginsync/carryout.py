"""Carry out a plugin plan, and read back what each plugin ended on."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.claude.listing import active_in, command_output
from iglootools.tools.claude.plugin import PluginError
from iglootools.tools.claude.pluginsync.model import (
    PluginPlan,
    PluginStep,
    PluginStepProblem,
    PluginStepProblemKind,
    PluginSync,
    PluginSyncProblem,
    PluginSyncProblemKind,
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
        PluginSyncProblem(failure, name, command_output(result.stderr, result.stdout))
        for name, result in results
        if result.returncode != 0
    ]


def _carry_out_step(step: PluginStep, path: Path, *, run: Run) -> PluginStep:
    """Run `claude plugin <action>` for *step* in its project at *path*."""
    command = ["claude", "plugin", str(step.action), step.plugin, "--scope", "project"]
    result = run(command, path)
    if result.returncode != 0:
        return replace(
            step,
            problem=PluginStepProblem(
                PluginStepProblemKind.COMMAND_FAILED,
                command_output(result.stderr, result.stdout),
            ),
        )
    return step
