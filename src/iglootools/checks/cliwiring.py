"""What listing the checks takes and prints, for one project or for each."""

import subprocess
from pathlib import Path

import typer

from iglootools.checks import coverage, model, registry
from iglootools.project import Settings

FILES_OPTION = typer.Option("--files", help="Name the files each check reads.")


def project_context(root: Path, settings: Settings) -> model.Context:
    """Return what the checks of the project at *root* are declared from."""
    listed = subprocess.run(
        ["git", "ls-files"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return model.read_context(root, frozenset(listed.stdout.splitlines()), settings)


def coverage_of(root: Path, settings: Settings) -> coverage.Coverage:
    """
    Return every check of the project at *root*, with the files each one reads.

    Raises registry.UnknownNeedError for a test suite needing what nothing checks, and
    coverage.ToolConfigError for a dprint.json or .rumdl.toml that cannot be read.
    """
    context = project_context(root, settings)
    return coverage.compute_coverage(registry.available(context), context)


def format_coverage_error(
    error: registry.UnknownNeedError | coverage.ToolConfigError,
) -> str:
    """Return the message for an error coverage_of() raised."""
    match error:
        case registry.UnknownNeedError():
            return f"[tool.iglootools.test] {error}."
        case coverage.ToolConfigError():
            cause = error.__cause__ or "not a JSON object"
            return f"Cannot read {error.path}, to list the files it covers: {cause}."
