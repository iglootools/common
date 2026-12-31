"""What `claude plugin` lists: marketplaces, and plugins installed."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from iglootools.foundation.process import Run, capture
from iglootools.tools.claude.plugin import (
    PluginError,
    PluginFailureKind,
)

type Installs = dict[tuple[str, Path], str]
"""The version installed for each (plugin, project directory), at project scope."""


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


def installed(directory: Path, *, run: Run = capture) -> Installs:
    """
    Return every plugin installed at project scope, by plugin and project directory.

    Raises PluginError when `claude plugin list --json` fails or prints no JSON list.
    """
    return project_installs(list_plugins(directory, run=run))


def project_installs(listing: Sequence[dict[str, Any]]) -> Installs:
    """Return the project-scope installs of *listing*."""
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
        for entry in list_plugins(path, run=run)
        if entry.get("scope") == "project"
        and entry.get("projectPath")
        and Path(entry["projectPath"]).resolve() == here
    }


def list_plugins(directory: Path, *, run: Run) -> list[dict[str, Any]]:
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
            output=command_output(result.stderr, result.stdout),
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


def command_output(stderr: str, stdout: str) -> str:
    """Return what a failed command said."""
    return (stderr or stdout).strip()
