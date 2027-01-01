"""What a check is, and the project it is run on."""

import json
import tomllib
from dataclasses import dataclass, field
from enum import StrEnum, auto
from itertools import accumulate
from pathlib import Path
from typing import Any

from iglootools.foundation.rules import Rule
from iglootools.preflight import requirements
from iglootools.preflight.requirements import Requirement
from iglootools.projectfacts.metadata import builds_package, has_python_package
from iglootools.projectfacts.settings import Settings

COMMON_PROJECT = "iglootools"
"""The [project] name of iglootools/common, which runs the checks of its own files."""


class Family(StrEnum):
    """A kind of check, and the command and task prefix that runs its members."""

    LINT = auto()
    FMT = auto()
    GEN = auto()
    LOCK = auto()
    TEST = auto()
    PREFLIGHT = auto()
    """Only the project's own commands, which the full preflight runs last."""


class Kind(StrEnum):
    """How a check runs."""

    COMMAND = auto()
    """A program, by its argv."""
    IGLOOTOOLS = auto()
    """An iglootools command, in the same process, by its arguments."""


TOOLCHAIN = requirements.TASKS
"""What a check needs: git, mise, the tools mise.toml pins and the dependencies."""


class Finder(StrEnum):
    """How the files a check reads are found among the tracked files."""

    GLOBS = auto()
    """The files its globs match, less those its excludes match."""
    SHELL = auto()
    """The scripts `repo checks lint shell` finds, by suffix or shebang."""
    DPRINT = auto()
    """The extensions dprint.json's plugins format, less its excludes."""
    RUMDL = auto()
    """Its globs, less the exclude of .rumdl.toml."""


@dataclass(frozen=True)
class Files:
    """
    The tracked files a check reads, as globs over paths relative to the root.

    A glob matches the whole path (`**/*.md` for every Markdown file). An exclude is
    a glob, or a directory that ends with `/`. The tool's own configuration may still
    skip a file the globs match.
    """

    globs: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    finder: Finder = Finder.GLOBS


@dataclass(frozen=True)
class Check:
    """
    One check: its family and name, what it runs, and what it needs.

    *fix* is the check that rewrites what a failing lint finds, by its family and name,
    None when a person fixes it. *quick* says whether preflight-quick runs a test.
    """

    family: Family
    name: str
    description: str
    kind: Kind
    argv: tuple[str, ...]
    needs: tuple[Requirement, ...] = TOOLCHAIN
    fix: tuple[Family, str] | None = None
    quick: bool = True
    own: bool = False
    """Whether it runs one of the project's own commands, not iglootools'."""
    on_runtime: bool = False
    """Whether it is a test suite that runs against a test runtime."""
    files: Files | None = None
    """The files it reads; None when they are no fixed set, as for a test suite."""
    rules: tuple[Rule, ...] = ()
    """The sections of common's guidelines it enforces; none for an own command."""

    @property
    def task(self) -> str:
        """Return the check's full name: its family's and its own, as `lint-types`."""
        return task_name(self.family, self.name)


def task_name(family: Family, name: str) -> str:
    """Return *name* with *family* in front, which a generator goes without."""
    return name if family == Family.GEN else f"{family}-{name}"


def check_command(family: Family, name: str) -> str:
    """Return the command line that runs the check *name* of *family* alone."""
    return f"iglootools repo checks {family} {name}"


@dataclass(frozen=True)
class Context:
    """What decides which checks apply: the project's files and settings."""

    root: Path
    tracked: frozenset[str]
    pyproject: dict[str, Any]
    scripts: frozenset[str]
    """The scripts package.json defines."""
    settings: Settings = field(default_factory=Settings)
    runtime: str | None = None
    """The test runtime asked for, by name; None for the project's default."""

    @property
    def is_python(self) -> bool:
        """Whether the project has Python of its own to check (python-tooling.md)."""
        return has_python_package(self.pyproject)

    @property
    def builds_package(self) -> bool:
        """Whether the project itself is a package, not only its workspace members."""
        return builds_package(self.pyproject)

    @property
    def is_common(self) -> bool:
        """Whether the project is iglootools/common itself."""
        return bool(self.pyproject.get("project", {}).get("name") == COMMON_PROJECT)

    @property
    def tool(self) -> dict[str, Any]:
        """Return pyproject.toml's `[tool]` table."""
        return self.pyproject.get("tool", {})

    def has(self, path: str) -> bool:
        """Whether git tracks *path*, or a file under it when it ends with `/`."""
        if path.endswith("/"):
            return any(tracked.startswith(path) for tracked in self.tracked)
        return path in self.tracked


def read_context(root: Path, tracked: frozenset[str], settings: Settings) -> Context:
    """Return the context of the project at *root*, whose tracked files are given."""
    pyproject_path = root / "pyproject.toml"
    pyproject = (
        tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        if pyproject_path.is_file()
        else {}
    )
    package_json = root / "package.json"
    scripts: dict[str, Any] = (
        json.loads(package_json.read_text(encoding="utf-8")).get("scripts", {})
        if package_json.is_file()
        else {}
    )
    return Context(root, tracked, pyproject, frozenset(scripts), settings)


def groups(checks: list[Check], family: Family) -> dict[str, list[Check]]:
    """
    Return the groups of *family*'s checks: a name prefix two or more share.

    `fmt` groups `fmt-ruff` and `fmt-dprint`, so `lint fmt` runs both.
    """
    members = [check for check in checks if check.family == family and not check.own]
    names = {check.name for check in members}
    prefixes = dict.fromkeys(
        prefix for check in members for prefix in _prefixes(check.name)
    )
    found = {
        prefix: [check for check in members if prefix in _prefixes(check.name)]
        for prefix in prefixes
        if prefix not in names
    }
    return {prefix: grouped for prefix, grouped in found.items() if len(grouped) > 1}


def _prefixes(name: str) -> list[str]:
    """Return what *name* starts with, dash by dash: `a` and `a-b` for `a-b-c`."""
    return list(accumulate(name.split("-")[:-1], "{}-{}".format))
