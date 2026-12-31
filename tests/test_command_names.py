"""
Every command iglootools runs or tells a project to run is one it has.

These names are text, so renaming a command leaves them behind with nothing to say so.
"""

import shlex
from pathlib import Path

import pytest
import typer
from typer.core import TyperGroup

from iglootools.adoption import renames
from iglootools.checkouts import fromrelease
from iglootools.cli import app
from iglootools.foundation.versions import parse_version
from iglootools.project.settings import Settings
from iglootools.standards.checks import misetasks
from iglootools.standards.checks.model import Context, Kind
from iglootools.standards.checks.registry import assemble

EVERYTHING = Context(
    Path("/nowhere"),
    frozenset(
        {
            "src/demo/__init__.py",
            "tests/test_demo.py",
            "demo/demo.sh",
            "uv.lock",
            "mise.lock",
            "build-constraints.txt",
            "pnpm-lock.yaml",
            "renovate.json",
            "dprint.json",
            ".github/workflows/preflight.yml",
        },
    ),
    {
        "project": {"name": "demo"},
        "build-system": {"requires": ["hatchling"]},
        "tool": {"importlinter": {}},
    },
    frozenset(),
    Settings(),
)
"""A project with a file of each kind, so with nearly every check."""


def _is_command(words: list[str]) -> bool:
    """Tell whether *words*, without `iglootools`, start with a command's full name."""
    command = typer.main.get_command(app)
    for word in words:
        if not isinstance(command, TyperGroup):
            return True
        if word not in command.commands:
            return False
        command = command.commands[word]
    return not isinstance(command, TyperGroup)


def _after_iglootools(command: str) -> list[str]:
    words = shlex.split(command)
    return words[words.index("iglootools") + 1 :]


def test_every_command_a_check_runs_exists() -> None:
    commands = [
        list(check.argv)
        for check in assemble.available(EVERYTHING)
        if check.kind == Kind.IGLOOTOOLS
    ]
    assert commands
    assert [each for each in commands if not _is_command(each)] == []


def test_every_command_a_generated_mise_task_runs_exists() -> None:
    tasks = [
        *misetasks.aliases(assemble.available(EVERYTHING)),
        *misetasks.reports(EVERYTHING),
    ]
    missing = [t.name for t in tasks if not _is_command(_after_iglootools(t.run))]
    assert missing == []


def test_every_command_adopting_renames_to_exists() -> None:
    missing = [
        new for _, new in renames.RENAMED if not _is_command(_after_iglootools(new))
    ]
    assert missing == []


@pytest.mark.parametrize("scope", list(fromrelease.Scope))
def test_the_command_another_release_adopts_by_exists(scope: fromrelease.Scope) -> None:
    command = fromrelease.adopt_command(
        scope,
        Path("/work"),
        parse_version("7.0.0"),
        dry_run=False,
    )
    assert _is_command(command[command.index(scope) :])
