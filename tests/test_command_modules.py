"""
Every command's code is where its name says.

docs/internals.md › The `iglootools` command.
"""

import inspect
from collections.abc import Iterator

import typer
from typer.core import TyperCommand, TyperGroup

from iglootools.cli import app

SHARED_MODULE = {
    f"{scope} checks {command}": "family_cmds"
    for scope in ("repo", "workspace")
    for command in ("preflight", "lint", "fmt", "gen", "lock", "test")
}
"""The commands in a module made for several, which is not named after one."""


def _modules(command: object, path: str = "") -> Iterator[tuple[str, str]]:
    """Yield each command people are shown in a group, and its function's module."""
    if isinstance(command, TyperGroup):
        for name, each in command.commands.items():
            if not each.hidden:
                yield from _modules(each, f"{path} {name}".strip())
    elif isinstance(command, TyperCommand) and command.callback and " " in path:
        yield path, str(inspect.unwrap(command.callback).__module__)


MODULES = dict(_modules(typer.main.get_command(app)))


def _split(module: str) -> tuple[list[str], list[str]]:
    """Return the packages of *module* above its `cli`, and what is below it."""
    parts = module.split(".")
    cli = parts.index("cli")
    return parts[1:cli], parts[cli + 1 :]


def _is_in_its_package(command: str, module: str) -> bool:
    _, group, _ = command.split()
    packages, _ = _split(module)
    return group.replace("-", "") in packages


def _is_in_its_module(command: str, module: str) -> bool:
    """Tell whether *module* is the command's own, or its group's only one."""
    scope, _, name = command.split()
    _, below = _split(module)
    own = SHARED_MODULE.get(command, f"{name.replace('-', '_')}_cmd")
    return below in ([], [own], [scope, own])


def test_every_command_is_in_the_package_of_its_group() -> None:
    misplaced = {
        command: module
        for command, module in MODULES.items()
        if not _is_in_its_package(command, module)
    }
    assert misplaced == {}


def test_every_command_is_in_the_module_of_its_name() -> None:
    misnamed = {
        command: module
        for command, module in MODULES.items()
        if not _is_in_its_module(command, module)
    }
    assert misnamed == {}


def test_every_shared_module_still_holds_its_commands() -> None:
    assert sorted(SHARED_MODULE.keys() - MODULES.keys()) == []
