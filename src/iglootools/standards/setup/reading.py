"""Read a project's files into what the setup rules judge."""

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

from iglootools.foundation import jsonc
from iglootools.standards.setup.model import (
    CLAUDE_SETTINGS,
    DEPENDABOT,
    DEVCONTAINER,
    DPRINT,
    GITIGNORE,
    MISE_TASKS,
    MISE_TOML,
    PNPM_WORKSPACE,
    PYPROJECT,
    REFACTORING_SCRIPTS,
    RENOVATE,
    RUMDL,
    VSCODE_EXTENSIONS,
    VSCODE_SETTINGS,
    Project,
)

_RUNS_GIT = re.compile(r"""[\[(]\s*["']git["']\s*,""")


@dataclass(frozen=True)
class ProjectSource:
    """
    Where a project's files are read from: its root, and what git says of them.

    *tracked* is every file git tracks, and *executables* those it tracks as
    executable. *texts* holds files that are changed but not written yet, by their
    path relative to the root: they are read in place of the ones on disk. *today*
    defaults to the current day in UTC.
    """

    root: Path
    tracked: frozenset[str]
    executables: frozenset[str] = frozenset()
    texts: Mapping[Path, str] = field(default_factory=dict[Path, str])
    today: date | None = None

    def read(self, path: Path) -> str | None:
        """Return the text of *path*, None when absent or not UTF-8 text."""
        return self.texts[path] if path in self.texts else _text(self.root / path)


def read_project(source: ProjectSource) -> Project:
    """Read the files the rules check from the project *source* describes."""
    root, tracked, read = source.root, source.tracked, source.read
    mise_text = read(MISE_TOML) or ""
    pyproject_text = read(PYPROJECT)
    gitignore_text = read(GITIGNORE)
    dependabot_text = read(DEPENDABOT)
    task_dir = root / MISE_TASKS
    return Project(
        mise=tomllib.loads(mise_text),
        mise_lines=tuple(mise_text.splitlines()),
        file_tasks={
            path.relative_to(task_dir).as_posix().replace("/", ":"): text
            for path in sorted(task_dir.rglob("*"))
            if path.is_file() and (text := read(path.relative_to(root))) is not None
        }
        if task_dir.is_dir()
        else {},
        pyproject=tomllib.loads(pyproject_text) if pyproject_text is not None else None,
        pyproject_lines=tuple((pyproject_text or "").splitlines()),
        gitignore=tuple(gitignore_text.splitlines())
        if gitignore_text is not None
        else None,
        renovate=_json(read(RENOVATE)),
        claude_settings=_json(read(CLAUDE_SETTINGS)),
        claude_settings_tracked=CLAUDE_SETTINGS.as_posix() in tracked,
        has_uv_lock=(root / "uv.lock").is_file(),
        directories=frozenset(p.name for p in root.iterdir() if p.is_dir()),
        tracked=tracked,
        conftest=read(Path("tests/conftest.py")),
        runs_git=any(
            _RUNS_GIT.search(read(Path(path)) or "")
            for path in sorted(tracked)
            if path.endswith(".py") and not path.startswith(REFACTORING_SCRIPTS)
        ),
        name=root.resolve().name,
        dependabot=tuple(dependabot_text.splitlines())
        if dependabot_text is not None
        else None,
        vscode_settings=_jsonc(read(VSCODE_SETTINGS)),
        vscode_settings_lines=_lines(read(VSCODE_SETTINGS)),
        vscode_extensions=_jsonc(read(VSCODE_EXTENSIONS)),
        vscode_extensions_lines=_lines(read(VSCODE_EXTENSIONS)),
        devcontainer=_jsonc(read(DEVCONTAINER)),
        devcontainer_lines=_lines(read(DEVCONTAINER)),
        executables=source.executables,
        conftests={
            path: text
            for path in sorted(tracked)
            if Path(path).name == "conftest.py"
            and (text := read(Path(path))) is not None
        },
        dprint=_jsonc(read(DPRINT)),
        dprint_lines=_lines(read(DPRINT)),
        rumdl=_toml(read(RUMDL)),
        rumdl_lines=_lines(read(RUMDL)),
        dockerfiles={
            path: text
            for path in sorted(tracked)
            if is_dockerfile(path) and (text := read(Path(path))) is not None
        },
        pnpm_workspace_lines=_lines(read(PNPM_WORKSPACE)),
        today=source.today or datetime.now(UTC).date(),
    )


def is_dockerfile(path: str) -> bool:
    """Tell whether *path* names a Dockerfile or a Containerfile, by its name."""
    name = Path(path).name
    return name.startswith(("Dockerfile", "Containerfile")) or name.endswith(
        ".Dockerfile",
    )


def _toml(text: str | None) -> Mapping[str, object] | None:
    """Read *text* as TOML; None when there is none, or it is not TOML."""
    if text is None:
        return None
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None


def _jsonc(text: str | None) -> object:
    """Read *text* as JSON with comments; None when there is none, {} when invalid."""
    if text is None:
        return None
    try:
        return jsonc.loads(text)
    except ValueError:
        return {}


def _lines(text: str | None) -> tuple[str, ...]:
    return tuple((text or "").splitlines())


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError, IsADirectoryError, UnicodeDecodeError:
        return None


def _json(text: str | None) -> Mapping[str, object] | None:
    if text is None:
        return None
    try:
        loaded: object = json.loads(text)
    except json.JSONDecodeError:
        return None
    return cast("Mapping[str, object]", loaded) if isinstance(loaded, dict) else None
