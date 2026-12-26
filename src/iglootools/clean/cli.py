"""The `iglootools clean` command."""

from pathlib import Path
from textwrap import indent
from typing import Annotated

import typer

from iglootools.clean import leftovers as core
from iglootools.clean.output import format_leftovers
from iglootools.clean.owntasks import DELETE, LIST, run_own_tasks
from iglootools.cliwiring import (
    Mark,
    ensure,
    invocation,
    marked,
    relative_path,
    say,
    spinning,
    tool_settings,
    warn,
)
from iglootools.git.local import GitStepError, worktrees
from iglootools.preflight import requirements
from iglootools.sizes import format_size


def clean(
    ctx: typer.Context,
    *,
    everything: Annotated[
        bool,
        typer.Option(
            "--everything",
            help="Also clean the project's other worktrees, and what the project left"
            " on this computer, which can be slow to get back.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Do not ask before --everything deletes."),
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

    With --everything, does the same in every worktree of the project, then runs the
    project's own tasks listed under tool.iglootools.tasks.clean, for what only the
    project knows about, such as virtual machines and container images. Lists it all,
    and asks, before deleting anything.

    Leaves .venv, which `iglootools python reinstall` recreates, and merged branches
    and their worktrees, which `iglootools repo prune-branches` deletes.
    """
    root = invocation(ctx).root
    tasks = tool_settings(ctx).clean_tasks if everything else ()
    if tasks:
        ensure(ctx, requirements.BUILD)
    found = _find(root, everything=everything)
    _print_found(found, root, dry_run=dry_run)
    if not _run_own_tasks(root, tasks, LIST):
        raise typer.Exit(1)
    if dry_run:
        return
    if everything and not yes:
        typer.confirm("Delete all of this?", abort=True, err=True)
    # The project's tasks first: running them compiles bytecode again.
    own_deleted = _run_own_tasks(root, tasks, DELETE)
    if not (_delete(found, root) and own_deleted):
        raise typer.Exit(1)


def _find(root: Path, *, everything: bool) -> dict[Path, list[core.Leftover]]:
    try:
        checkouts = worktrees(root) if everything else [root]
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


def _run_own_tasks(root: Path, tasks: tuple[str, ...], option: str) -> bool:
    """Run each of the project's own *tasks* with *option*; tell whether all passed."""
    failed = run_own_tasks(root, tasks, option)
    for task in failed:
        warn(marked(Mark.FAILED, f"mise run {task} {option} failed."))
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
