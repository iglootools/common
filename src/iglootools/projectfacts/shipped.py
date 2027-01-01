"""The command a project ships and the modules behind it, read from what it tracks."""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from iglootools.projectfacts.metadata import builds_package


@dataclass(frozen=True)
class Shipped:
    """What a project's own package installs and holds, or else its members' do."""

    commands: tuple[str, ...] = ()
    """The names of the commands it installs, its `[project.scripts]`."""
    modules: tuple[str, ...] = ()
    """The top-level modules of its packages, by path, without a package's own files."""


NOTHING_SHIPPED = Shipped()


def read_shipped(root: Path, tracked: frozenset[str]) -> Shipped:
    """
    Return what the project at *root* ships, *tracked* being the files git tracks.

    The project's own package counts alone when it is one: its workspace members then
    hold its development commands. Nothing is shipped without a pyproject.toml.
    """
    if "pyproject.toml" not in tracked:
        return NOTHING_SHIPPED
    pyproject = _read_pyproject(root / "pyproject.toml")
    shipping = (
        {PurePosixPath(): pyproject}
        if builds_package(pyproject)
        else {
            directory: _read_pyproject(root / directory / "pyproject.toml")
            for directory in _member_directories(pyproject, tracked)
        }
    )
    return Shipped(
        commands=tuple(
            sorted(
                command
                for member in shipping.values()
                for command in member.get("project", {}).get("scripts", {})
            ),
        ),
        modules=tuple(
            sorted(
                module
                for directory, member in shipping.items()
                for module in _top_level_modules(directory, member, tracked)
            ),
        ),
    )


def _read_pyproject(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _member_directories(
    pyproject: Mapping[str, Any],
    tracked: frozenset[str],
) -> list[PurePosixPath]:
    """Return the directory of each member of the project's uv workspace."""
    workspace = pyproject.get("tool", {}).get("uv", {}).get("workspace", {})
    return [
        path.parent
        for path in sorted(map(PurePosixPath, tracked))
        if path.name == "pyproject.toml"
        and any(path.parent.full_match(glob) for glob in workspace.get("members", []))
    ]


def _top_level_modules(
    directory: PurePosixPath,
    pyproject: Mapping[str, Any],
    tracked: frozenset[str],
) -> set[str]:
    """Return the modules and packages directly under the package in *directory*."""
    settings = pyproject.get("tool", {}).get("iglootools", {})
    name = pyproject.get("project", {}).get("name", "")
    package = settings.get("package") or re.sub(r"[-.]+", "_", name).lower()
    return {
        (base / path.relative_to(base).parts[0]).as_posix()
        for base in (directory / package, directory / "src" / package)
        for path in map(PurePosixPath, tracked)
        if path.suffix == ".py"
        and path.is_relative_to(base)
        and path.relative_to(base).parts[0] not in {"__init__.py", "__main__.py"}
    }
