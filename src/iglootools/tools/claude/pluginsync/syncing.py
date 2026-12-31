"""Sync the plugins: read, decide, then carry it out unless it is a dry run."""

from collections.abc import Sequence
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.claude.pluginsync.carryout import carry_out
from iglootools.tools.claude.pluginsync.facts import read_plugin_facts
from iglootools.tools.claude.pluginsync.model import (
    PluginSync,
)
from iglootools.tools.claude.pluginsync.plan import plan_plugins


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
