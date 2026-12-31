"""The wording of the plugin updates, for the CLI modules to print."""

from iglootools.tools.claude.plugin import PluginError, PluginFailureKind
from iglootools.tools.claude.pluginsync.model import (
    PluginStep,
    PluginStepProblem,
    PluginStepProblemKind,
    PluginSyncProblem,
    PluginSyncProblemKind,
)


def format_plugin_error(error: PluginError) -> str:
    """Return why a project's plugins could not be read, listed or updated."""
    command = " ".join(error.command)
    match error.kind:
        case PluginFailureKind.UNREADABLE_SETTINGS:
            return f"{error.path}: {error.output}"
        case PluginFailureKind.INVALID_SETTINGS:
            return f"{error.path}: not a JSON object"
        case PluginFailureKind.COMMAND_FAILED:
            return f"{command} failed: {_said(error.output)}"
        case PluginFailureKind.INVALID_OUTPUT:
            return f"{command} printed no JSON: {error.output}"


def format_plugin_step(step: PluginStep, *, dry_run: bool) -> str:
    """Return what a plugin of a project needed, and the version it ended on."""
    would = "would " if dry_run else ""
    version = f": {step.version}" if step.version is not None else ""
    return f"{would}{step.action} plugin {step.plugin}{version}"


def format_plugin_step_problem(
    step: PluginStep,
    problem: PluginStepProblem | PluginError,
) -> str:
    """Return why *step*'s plugin is not installed and enabled."""
    match problem:
        case PluginError():
            return format_plugin_error(problem)
        case PluginStepProblem():
            return _plugin_step_problem_kind(step, problem)


def _plugin_step_problem_kind(step: PluginStep, problem: PluginStepProblem) -> str:
    match problem.kind:
        case PluginStepProblemKind.COMMAND_FAILED:
            return f"claude plugin {step.action} failed: {_said(problem.output)}"
        case PluginStepProblemKind.NOT_LISTED:
            return (
                f"claude plugin {step.action} succeeded, but Claude Code does not list "
                "the plugin for the project"
            )
        case PluginStepProblemKind.NOT_ENABLED:
            return (
                "installed, but not enabled in the project: a "
                ".claude/settings.local.json may turn it off"
            )


def format_plugin_sync_problem(problem: PluginSyncProblem | PluginError) -> str:
    """Return what went wrong in syncing the plugins, beyond any one plugin."""
    match problem:
        case PluginError():
            return format_plugin_error(problem)
        case PluginSyncProblem():
            return _plugin_sync_problem(problem)


def _plugin_sync_problem(problem: PluginSyncProblem) -> str:
    match problem.kind:
        case PluginSyncProblemKind.NO_CLAUDE:
            return (
                "claude not found, so no plugin was synced: install Claude Code, "
                "or pass --skip-plugins"
            )
        case PluginSyncProblemKind.UNREADABLE_SETTINGS:
            detail = format_plugin_error(problem.error) if problem.error else ""
            return f"{problem.name}: {detail}"
        case PluginSyncProblemKind.UNDECLARED_MARKETPLACE:
            return (
                f"marketplace {problem.name} is not known here, and no project "
                "declares where it is"
            )
        case PluginSyncProblemKind.MARKETPLACE_NOT_ADDED:
            return f"marketplace {problem.name} not added: {_said(problem.output)}"
        case PluginSyncProblemKind.MARKETPLACE_NOT_REFRESHED:
            return f"marketplace {problem.name} not refreshed: {_said(problem.output)}"


def format_user_scoped(plugin: str) -> str:
    """Return the warning for a plugin installed at user scope, and how to remove it."""
    return (
        f"{plugin} is installed at user scope, so it loads in every session, "
        "iglootools project or not; each project installs it for itself. "
        f"Remove it: claude plugin uninstall {plugin} --scope user"
    )


def _said(output: str) -> str:
    return output or "no reason given"
