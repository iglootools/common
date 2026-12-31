from pathlib import Path

from iglootools.tools.claude import output as claude_output
from iglootools.tools.claude.plugin import PluginError, PluginFailureKind
from iglootools.tools.claude.pluginsync.model import (
    PluginSyncProblem,
    PluginSyncProblemKind,
)


def test_a_marketplace_that_failed_without_output_says_so() -> None:
    problem = PluginSyncProblem(PluginSyncProblemKind.MARKETPLACE_NOT_ADDED, "x")
    assert claude_output.format_plugin_sync_problem(problem) == (
        "marketplace x not added: no reason given"
    )


def test_a_failed_claude_command_names_it_and_what_it_said() -> None:
    error = PluginError(
        PluginFailureKind.COMMAND_FAILED,
        command=["claude", "plugin", "list", "--json"],
        output="not logged in",
    )
    assert claude_output.format_plugin_error(error) == (
        "claude plugin list --json failed: not logged in"
    )


def test_settings_that_are_not_an_object_name_the_file() -> None:
    error = PluginError(
        PluginFailureKind.INVALID_SETTINGS,
        path=Path(".claude/settings.json"),
    )
    assert claude_output.format_plugin_error(error) == (
        ".claude/settings.json: not a JSON object"
    )
