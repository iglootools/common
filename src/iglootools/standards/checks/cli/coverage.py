"""What listing the checks takes and prints, for one project or for each."""

import subprocess
from pathlib import Path

import typer

from iglootools.projectfacts.settings import Settings
from iglootools.standards.checks import coverage, model
from iglootools.standards.checks.registry import assemble, suites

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

    Raises suites.UnknownNeedError for a test suite needing what nothing checks,
    assemble.TakenNameError for an own command named as another check, and
    coverage.ToolConfigError for a dprint.json or .rumdl.toml that cannot be read.
    """
    context = project_context(root, settings)
    return coverage.compute_coverage(assemble.available(context), context)


def format_coverage_error(
    error: suites.UnknownNeedError | assemble.TakenNameError | coverage.ToolConfigError,
) -> str:
    """Return the message for an error coverage_of() raised."""
    match error:
        case suites.UnknownNeedError():
            return f"[tool.iglootools.test] {error}."
        case assemble.TakenNameError():
            return format_taken_name(error)
        case coverage.ToolConfigError():
            cause = error.__cause__ or "not a JSON object"
            return f"Cannot read {error.path}, to list the files it covers: {cause}."


def format_taken_name(error: assemble.TakenNameError) -> str:
    """Return the message for an own command that has the name of another check."""
    check = error.check
    return (
        f"[tool.iglootools.commands] has a {check.family} command {check.name!r}, but"
        f" `iglootools repo checks {check.family} {check.name}` already runs another:"
        " rename it. A gen command is also the lint of its name, so it needs no lint"
        " command."
    )
