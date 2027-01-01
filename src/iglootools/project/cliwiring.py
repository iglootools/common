"""What the commands that run a mise task, or a project's own command, share."""

import os
import shlex
import shutil
from collections.abc import Sequence
from pathlib import Path

import typer

from iglootools.cliwiring.console import Mark, marked, warn
from iglootools.projectfacts.owncommands import argv_of, located, run_each, run_program
from iglootools.projectfacts.settings import OwnCommand

EXTRA_ARGS = {"allow_extra_args": True, "ignore_unknown_options": True}
"""Lets the arguments after the task through to it."""


def run_own_commands(
    root: Path,
    commands: Sequence[OwnCommand],
    *,
    options: Sequence[str] = (),
) -> bool:
    """Run each of the project's own *commands*, and tell whether all passed."""

    def execute(argv: Sequence[str]) -> int:
        return run_program(located(argv, root, which=shutil.which), root, os.environ)

    failed = run_each(commands, execute, options=options)
    for command in failed:
        warn(marked(Mark.FAILED, f"{shlex.join(argv_of(command))} failed."))
    return not failed


FIX_OPTION = typer.Option(
    "--fix",
    help="Run `repo checks fmt` first, so formatting alone never fails the task.",
)
