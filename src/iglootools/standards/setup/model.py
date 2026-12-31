"""What the setup rules read of a project: its files, parsed and as lines."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from itertools import accumulate
from pathlib import Path
from typing import cast

from iglootools.project import taskblock
from iglootools.project.metadata import builds_package, has_python_package

MISE_TOML = Path("mise.toml")


MISE_TASKS = Path("mise-tasks")


PYPROJECT = Path("pyproject.toml")


GITIGNORE = Path(".gitignore")


RENOVATE = Path("renovate.json")


DEPENDABOT = Path(".github/dependabot.yml")


VSCODE_SETTINGS = Path(".vscode/settings.json")


VSCODE_EXTENSIONS = Path(".vscode/extensions.json")


DEVCONTAINER = Path(".devcontainer/devcontainer.json")


CLAUDE_SETTINGS = Path(".claude/settings.json")


DPRINT = Path("dprint.json")


EXECUTABLE_MODE = "100755"
"""The mode git tracks an executable file with."""


RUMDL = Path(".rumdl.toml")


PNPM_WORKSPACE = Path("pnpm-workspace.yaml")


COMMON_PACKAGE = "iglootools"


REFACTORING_SCRIPTS = "tmp-refactoring/"
"""Where a reproducible refactoring's script lives while its pull request is open."""


@dataclass(frozen=True)
class Project:
    """A project's files, as the rules read them: parsed, and as lines."""

    mise: Mapping[str, object]
    mise_lines: tuple[str, ...]
    file_tasks: Mapping[str, str]
    """Each file task under `mise-tasks/`, by its task name, to its content."""
    pyproject: Mapping[str, object] | None
    pyproject_lines: tuple[str, ...]
    gitignore: tuple[str, ...] | None
    renovate: Mapping[str, object] | None
    claude_settings: Mapping[str, object] | None
    claude_settings_tracked: bool
    has_uv_lock: bool
    directories: frozenset[str]
    """The top-level directories of the project."""
    tracked: frozenset[str] = frozenset()
    """Every file git tracks, as a path relative to the root."""
    conftest: str | None = None
    """The root `tests/conftest.py`, when there is one."""
    runs_git: bool = False
    """Whether a tracked Python file runs git, as a command's first word.

    A refactoring script under `tmp-refactoring/` is left out: no test runs it, and
    its pull request deletes it (git.md).
    """
    name: str = ""
    """The name of the directory the project is checked out in."""
    dependabot: tuple[str, ...] | None = None
    """The lines of `.github/dependabot.yml`, None when there is none."""
    vscode_settings: object = None
    """`.vscode/settings.json`, read with its comments left out; None if absent."""
    vscode_settings_lines: tuple[str, ...] = ()
    vscode_extensions: object = None
    """`.vscode/extensions.json`, read as vscode_settings is."""
    vscode_extensions_lines: tuple[str, ...] = ()
    devcontainer: object = None
    """`.devcontainer/devcontainer.json`, read as vscode_settings is."""
    devcontainer_lines: tuple[str, ...] = ()
    executables: frozenset[str] = frozenset()
    """Every file git tracks as executable (mode 100755)."""
    conftests: Mapping[str, str] = field(default_factory=dict[str, str])
    """Every tracked `conftest.py`, by its path, to its content."""
    dprint: object = None
    """`dprint.json`, read as vscode_settings is."""
    dprint_lines: tuple[str, ...] = ()
    rumdl: Mapping[str, object] | None = None
    """`.rumdl.toml`, None when absent or unreadable."""
    rumdl_lines: tuple[str, ...] = ()
    dockerfiles: Mapping[str, str] = field(default_factory=dict[str, str])
    """Every tracked Dockerfile or Containerfile, by its path, to its content."""
    pnpm_workspace_lines: tuple[str, ...] = ()
    """The lines of `pnpm-workspace.yaml`, empty when there is none."""
    today: date | None = None
    """The day the rules run on, in UTC; None leaves out the rules that need it."""

    @property
    def tasks(self) -> Mapping[str, Mapping[str, object]]:
        """The tasks `mise.toml` defines, by name."""
        return cast("Mapping[str, Mapping[str, object]]", self.mise.get("tasks", {}))

    @property
    def is_python(self) -> bool:
        """Whether it builds a package or has one as a member (python-tooling.md)."""
        return has_python_package(self.pyproject or {})

    @property
    def builds_package(self) -> bool:
        """Whether the project itself is a package, which it can publish."""
        return builds_package(self.pyproject or {})

    @property
    def generated(self) -> frozenset[str]:
        """The tasks `iglootools repo mise-tasks` generated, between its markers."""

        def is_inside(inside: bool, line: str) -> bool:  # noqa: FBT001 -- accumulate passes it positionally
            return line.startswith(taskblock.BEGIN_PREFIX) or (
                inside and not line.startswith(taskblock.END_MARKER)
            )

        _, *inside = accumulate(self.mise_lines, is_inside, initial=False)
        return frozenset(
            match["name"]
            for line, generated in zip(self.mise_lines, inside, strict=True)
            if generated and (match := taskblock.TASK_HEADER.match(line)) is not None
        )

    @property
    def manages_python(self) -> bool:
        """
        Whether the project contains or manages Python code (claude-code.md).

        A `pyproject.toml` manages some, if only the iglootools command; a tracked
        `.py` file is some.
        """
        return self.pyproject is not None or any(
            path.endswith(".py") for path in self.tracked
        )

    @property
    def is_common(self) -> bool:
        """Whether the project is iglootools/common, whose package is iglootools."""
        return table(self.pyproject, "project").get("name") == COMMON_PACKAGE


def table(data: Mapping[str, object] | None, *keys: str) -> Mapping[str, object]:
    """Return the table at *keys* under *data*, empty when any is missing."""
    current: object = data or {}
    for key in keys:
        current = cast("Mapping[str, object]", current).get(key, {})
        if not isinstance(current, dict):
            return {}
    return cast("Mapping[str, object]", current)
