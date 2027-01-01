"""
How a project's own commands run, as `[tool.iglootools.commands]` declares them.

The project says which program does its work, and iglootools runs that program, not a
mise task by its name: a task is a shorthand for a person, and a project may have none
(iglootools-cli.md › Declare the project's own commands).
"""

import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from iglootools.projectfacts.settings import OwnCommand

PROJECT_COMMAND_PREFIX = "iglootools-"
"""How the name of a project's own command line starts: `iglootools-<project>`."""

type Execute = Callable[[Sequence[str]], int]
"""Runs a command from the project's root, and returns its exit status."""


def in_environment(*argv: str) -> tuple[str, ...]:
    """Return *argv* run in the project's environment, as installed."""
    return ("uv", "run", "--no-sync", *argv)


def project_iglootools(*args: str) -> tuple[str, ...]:
    """
    Return what runs a project's own iglootools with *args*, from outside it.

    mise puts the tools the project pins on PATH and brings its environment up to date
    first, so the command is the release the project locks.
    """
    return ("mise", "exec", "--", *in_environment("iglootools", *args))


def argv_of(command: OwnCommand) -> tuple[str, ...]:
    """
    Return what runs *command*: `iglootools-<project>` in the project's environment.

    Any other program, such as `pnpm`, is one that mise puts on PATH.
    """
    return (
        in_environment(*command.argv)
        if command.argv[0].startswith(PROJECT_COMMAND_PREFIX)
        else command.argv
    )


def located(
    argv: Sequence[str],
    root: Path,
    *,
    which: Callable[[str], str | None],
) -> list[str]:
    """
    Return *argv* with its program where it is found, for the project at *root*.

    A program mise pins but the environment does not put on PATH, as outside a mise
    task, is run from where `mise which` finds it.
    """
    program, *rest = argv
    if which(program) is not None:
        return [program, *rest]
    found = subprocess.run(
        ["mise", "which", program],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    path = found.stdout.strip()
    return [path if found.returncode == 0 and path else program, *rest]


def run_program(argv: Sequence[str], root: Path, environ: Mapping[str, str]) -> int:
    """Run *argv* in *root*, its output to the terminal; return its exit status."""
    try:
        return subprocess.run(argv, cwd=root, env=dict(environ), check=False).returncode
    except FileNotFoundError:
        return 127


def run_each(
    commands: Sequence[OwnCommand],
    execute: Execute,
    *,
    options: Sequence[str] = (),
) -> list[OwnCommand]:
    """Run every one of *commands* with *options*, and return those that failed."""
    return [
        command for command in commands if execute([*argv_of(command), *options]) != 0
    ]
