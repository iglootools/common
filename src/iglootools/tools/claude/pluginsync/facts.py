"""Read which plugins the projects enable, and what the machine has."""

from collections.abc import Sequence
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.claude.listing import (
    known_marketplaces,
    list_plugins,
    project_installs,
    user_scoped,
)
from iglootools.tools.claude.plugin import (
    PROJECT_PLUGINS,
    PluginError,
    declared_marketplaces,
    enabled_plugins,
)
from iglootools.tools.claude.pluginsync.model import (
    PluginFacts,
    PluginSyncProblem,
    PluginSyncProblemKind,
)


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
    listing = list_plugins(directory, run=run)
    installs = project_installs(listing)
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
