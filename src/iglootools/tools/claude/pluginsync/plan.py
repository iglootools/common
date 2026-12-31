"""Decide which marketplaces and plugins to add, install or update."""

from iglootools.tools.claude.pluginsync.model import (
    PluginAction,
    PluginFacts,
    PluginPlan,
    PluginStep,
    PluginSyncProblem,
    PluginSyncProblemKind,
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
