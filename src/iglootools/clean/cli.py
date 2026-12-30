"""The `iglootools clean` command."""

import os
import shlex
import shutil
from collections.abc import Sequence
from pathlib import Path
from textwrap import indent
from typing import Annotated

import typer

from iglootools.build.owncommands import argv_of, located, run_each, run_program
from iglootools.clean import leftovers as core
from iglootools.clean.output import format_leftovers
from iglootools.cliwiring.console import Mark, marked, say, spinning, warn
from iglootools.cliwiring.invocation import invocation, relative_path, tool_settings
from iglootools.git.local import GitStepError
from iglootools.git.worktreelist import worktrees
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.project import OwnCommand
from iglootools.projectsettings import CLEAN
from iglootools.sizes import format_size


def clean(
    ctx: typer.Context,
    *,
    computer: Annotated[
        bool,
        typer.Option(
            "--computer",
            help="Also clean the project's other worktrees, and what the project left"
            " on this computer, which can be slow to get back.",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            "-n",
            help="Say what would be deleted, change nothing.",
        ),
    ] = False,
) -> None:
    """
    Delete what development leaves behind: build artifacts, caches and bytecode.

    In this checkout: build/, dist/, *.egg-info, the caches of the lints and tests,
    Python bytecode, and the directories that only bytecode keeps since their package
    was renamed or removed. All of it comes back by itself. Files git tracks stay.

    With --computer, does the same in every worktree of the project, then runs the
    project's own commands under tool.iglootools.commands.clean, for what only the
    project knows about, such as virtual machines and container images. Nothing asks
    first: --dry-run lists what would go.

    Leaves .venv, which `iglootools python reinstall` recreates, and merged branches
    and their worktrees, which `iglootools repo prune-branches` deletes.
    """
    root = invocation(ctx).root
    commands = tool_settings(ctx).commands_of(CLEAN) if computer else ()
    if commands:
        ensure(ctx, requirements.BUILD)
    found = _find(root, computer=computer)
    _print_found(found, root, dry_run=dry_run)
    # The project's commands first: running them compiles bytecode again.
    own_passed = _run_own_commands(root, commands, dry_run=dry_run)
    deleted = dry_run or _delete(found, root)
    if not (deleted and own_passed):
        raise typer.Exit(1)


def _find(root: Path, *, computer: bool) -> dict[Path, list[core.Leftover]]:
    try:
        checkouts = worktrees(root) if computer else [root]
        with spinning("Looking for what to delete"):
            return {checkout: core.find_leftovers(checkout) for checkout in checkouts}
    except GitStepError as error:
        warn(f"git cannot tell what it tracks in {root}: {error.output}")
        raise typer.Exit(1) from None


def _print_found(
    found: dict[Path, list[core.Leftover]],
    root: Path,
    *,
    dry_run: bool,
) -> None:
    size = core.total_size(leftover for each in found.values() for leftover in each)
    label = "[dry-run] " if dry_run else ""
    say(
        f"{label}To delete in the project, {format_size(size)}:"
        if size
        else f"{label}Nothing to delete in the project.",
    )
    for checkout, leftovers in found.items():
        if leftovers:
            say(f"  {'this checkout' if checkout == root else checkout}")
            say(indent("\n".join(format_leftovers(checkout, leftovers)), "    "))


def _run_own_commands(
    root: Path,
    commands: Sequence[OwnCommand],
    *,
    dry_run: bool,
) -> bool:
    """Run each of the project's own *commands*, and tell whether all passed."""

    def execute(argv: Sequence[str]) -> int:
        return run_program(located(argv, root, which=shutil.which), root, os.environ)

    failed = run_each(commands, execute, options=["--dry-run"] if dry_run else [])
    for command in failed:
        warn(marked(Mark.FAILED, f"{shlex.join(argv_of(command))} failed."))
    return not failed


def _delete(found: dict[Path, list[core.Leftover]], root: Path) -> bool:
    """Delete all of *found*, say what was freed, and tell whether nothing failed."""
    deletions = core.delete(
        [each for leftovers in found.values() for each in leftovers],
    )
    failed = [deletion for deletion in deletions if deletion.error is not None]
    for deletion in failed:
        path = relative_path(deletion.leftover.path, root)
        warn(marked(Mark.FAILED, f"{path}: {deletion.error}"))
    freed = core.total_size(d.leftover for d in deletions if d.error is None)
    if freed:
        say(marked(Mark.OK, f"Freed {format_size(freed)} in the project."))
    return not failed
