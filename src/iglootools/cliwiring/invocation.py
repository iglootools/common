"""What a command was invoked on: its root, the project there, and what it needs."""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import typer

from iglootools import process
from iglootools.cliwiring.console import warn
from iglootools.preflight import requirements
from iglootools.preflight.output import format_status
from iglootools.project import (
    Project,
    ProjectError,
    ProjectErrorKind,
    Settings,
    load_project,
    load_settings,
)
from iglootools.versions import InvalidVersionError, Version, parse_version

DRY_RUN_OPTION = typer.Option(
    "--dry-run",
    "-n",
    help="Say what would be done, change nothing.",
)


@dataclass(frozen=True)
class Invocation:
    """What the root command was given, shared with every subcommand."""

    root: Path


class MissingInvocationError(RuntimeError):
    """The root callback did not store an Invocation before a subcommand ran."""

    def __init__(self, obj: object) -> None:
        """Build the error from what ctx.obj held instead of an Invocation."""
        super().__init__(f"root callback did not run: ctx.obj is {obj!r}")
        self.obj = obj


def invocation(ctx: typer.Context) -> Invocation:
    """
    Return what the root command stored for *ctx*'s sub-command.

    Raises MissingInvocationError when the root callback did not run.
    """
    match ctx.find_root().obj:
        case Invocation() as found:
            return found
        case other:
            raise MissingInvocationError(other)


def relative_path(path: Path, root: Path) -> Path:
    """Return *path* relative to *root* when it is inside it, as given otherwise."""
    return path.relative_to(root) if path.is_relative_to(root) else path


def version_or_exit(text: str) -> Version:
    """Return the release *text* names as X.Y.Z, or exit 2 saying it names none."""
    try:
        return parse_version(text)
    except InvalidVersionError as error:
        warn(f"Give the version as X.Y.Z, not {error.text!r}.")
        raise typer.Exit(2) from error


def project(ctx: typer.Context) -> Project:
    """
    Return the project under --root.

    Exits 1, saying what is wrong with its pyproject.toml, when it cannot be loaded.
    """
    root = invocation(ctx).root
    try:
        return load_project(root)
    except ProjectError as error:
        warn(_describe_project_error(error, root))
        raise typer.Exit(1) from None


def tool_settings(ctx: typer.Context) -> Settings:
    """
    Return what the checks run, from `[tool.iglootools]` under --root.

    Exits 1, saying which setting is wrong, when one has the wrong shape.
    """
    root = invocation(ctx).root
    try:
        return load_settings(root)
    except ProjectError as error:
        warn(_describe_project_error(error, root))
        raise typer.Exit(1) from None


def _describe_project_error(error: ProjectError, root: Path) -> str:
    where = relative_path(error.path, root)
    match error.kind:
        case ProjectErrorKind.NO_PYPROJECT:
            return (
                f"{where} not found. Run iglootools from the project root, "
                "or pass --root."
            )
        case ProjectErrorKind.NO_PROJECT_NAME:
            return (
                f"{where} has no [project] name. Set [tool.iglootools] package to the "
                "import name of the project's package."
            )
        case ProjectErrorKind.INVALID_SETTING:
            return (
                f"{where}: {error.setting} in [tool.iglootools] has a wrong type or"
                " value. What each setting takes is in iglootools/common's"
                " guidelines/project-setup/iglootools-cli.md."
            )
        case ProjectErrorKind.UNKNOWN_SETTING:
            return (
                f"{where}: [tool.iglootools] has no setting {error.setting}. Every "
                "setting is listed in iglootools/common's "
                "guidelines/project-setup/iglootools-cli.md."
            )


def ensure(ctx: typer.Context, needed: Sequence[requirements.Requirement]) -> None:
    """
    Exit 1, saying how to fix each, unless every one of *needed* is met.

    Called by a subsystem's commands before their first change, so a missing tool stops
    them before any branch, pull request or tag exists.
    """
    missing = [
        result
        for result in requirements.check(
            needed,
            invocation(ctx).root,
            environ=os.environ,
        )
        if not result.ok
    ]
    for result in missing:
        warn(
            f"Missing {result.requirement.name} ({format_status(result)}): it "
            f"{result.requirement.purpose}. Fix: {result.requirement.fix}.",
        )
    if missing:
        warn("Run `iglootools preflight` to check everything.")
        raise typer.Exit(1)


def tool_runner() -> process.Run:
    """Return what runs a checkout's own tools: captured, without our environment."""
    return process.captured(process.child_environment(os.environ))
