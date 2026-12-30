"""What the setup rules read of a project: its files, parsed and as lines."""

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum, auto
from functools import reduce
from itertools import accumulate
from pathlib import Path
from typing import cast

from iglootools import jsonc
from iglootools.mise import taskblock
from iglootools.project import builds_package, has_python_package
from iglootools.projectsetup.fixes import (
    Fix,
)


class SetupRule(StrEnum):
    """A rule of the project-setup guidelines a project breaks."""

    TASK_MISSING = auto()
    TASK_UNREACHED = auto()
    TASK_NAME = auto()
    MULTI_LINE_TASK = auto()
    BARE_TOOL = auto()
    PYTHON_VERSION = auto()
    BUILD_CONSTRAINTS = auto()
    BUILD_HASHES = auto()
    TY_CONFIG = auto()
    PATCHING_BAN = auto()
    IGNORE_IMPORTS_REASON = auto()
    GITIGNORE_ENTRY = auto()
    RENOVATE_PRESET = auto()
    CLAUDE_PLUGIN = auto()
    INVALID_IGNORE = auto()
    UV_INTERPRETER = auto()
    DEPS_UV = auto()
    INSTALL_TASKS = auto()
    PYTEST_XDIST = auto()
    PYTEST_OPEN_RESOURCES = auto()
    FORMAT_TOOLS = auto()
    VERSIONING = auto()
    PACKAGING = auto()
    GIT_ENVIRONMENT = auto()
    COMMUNITY_FILE = auto()
    DEMO_CAST = auto()
    IGLOOTOOLS_PIN = auto()
    DEPENDABOT_UV = auto()
    DEPENDABOT_VERSION_UPDATES = auto()
    FORMATTER_RECOMMENDED = auto()
    DEVCONTAINER_EXTENSIONS = auto()
    DEVCONTAINER_SETTINGS = auto()
    MISE_WRITES_SETTINGS = auto()
    RUFF_CONFIG = auto()
    PATCHING_FIXTURE = auto()
    BOUNDARIES_CONFIG = auto()
    DPRINT_CONFIG = auto()
    RUMDL_CONFIG = auto()
    MISE_LOCKFILE = auto()
    RELEASE_AGE = auto()
    RELEASE_AGE_EXCEPTION = auto()
    IMAGE_DIGEST = auto()
    FILE_TASK = auto()
    RENOVATE_TOOL = auto()
    EXTENSION_RECOMMENDED = auto()
    FORMAT_ON_SAVE = auto()
    TY_EXTENSION = auto()


@dataclass(frozen=True)
class SetupFinding:
    """
    A broken rule, at a line of a file (1-based) relative to the project's root.

    *subject* is what the rule found (a task, a setting, an entry), and *expected*
    what it should be, when the rule knows. *fix* is the change to *path* that ends it,
    when there is one right result.
    """

    path: Path
    line: int
    rule: SetupRule
    subject: str
    expected: str | None = None
    fix: Fix | None = None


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


PREFLIGHT_WORKFLOW = ".github/workflows/preflight.yml"


COMMON_PACKAGE = "iglootools"


_RUNS_GIT = re.compile(r"""[\[(]\s*["']git["']\s*,""")


_MISE_RUN = re.compile(r"\bmise run ([\w:-]+)")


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

    def own_tasks(self, family: str) -> list[str]:
        """Return the own tasks `[tool.iglootools.tasks]` lists for *family*."""
        listed = table(self.pyproject, "tool", "iglootools", "tasks").get(family, [])
        return [name for name in cast("list[object]", listed) if isinstance(name, str)]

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


def table(data: Mapping[str, object] | None, *keys: str) -> Mapping[str, object]:
    """Return the table at *keys* under *data*, empty when any is missing."""
    current: object = data or {}
    for key in keys:
        current = cast("Mapping[str, object]", current).get(key, {})
        if not isinstance(current, dict):
            return {}
    return cast("Mapping[str, object]", current)


def task_line(project: Project, name: str) -> int:
    """Return the line of `mise.toml` defining task *name*, or 1."""
    headers = {f"[tasks.{name}]", f'[tasks."{name}"]'}
    return next(
        (
            number
            for number, line in enumerate(project.mise_lines, start=1)
            if line.strip() in headers
        ),
        1,
    )


def task_references(project: Project, name: str) -> list[str]:
    """Return the tasks *name* runs: its `depends`, its `run` entries, `mise run`."""
    if name in project.file_tasks:
        return [
            *_MISE_RUN.findall(project.file_tasks[name]),
            *_depends(project, name),
        ]
    return [
        *_depends(project, name),
        *(
            reference
            for entry in _run_entries(project.tasks.get(name, {}))
            for reference in _entry_references(entry)
        ),
    ]


def _run_entries(task: Mapping[str, object]) -> list[object]:
    run = task.get("run", [])
    return cast("list[object]", run) if isinstance(run, list) else [run]


def _entry_references(entry: object) -> list[str]:
    match entry:
        case str():
            return [name.split()[0] for name in _MISE_RUN.findall(entry)]
        case {"task": str(name)}:
            return [name.split()[0]]
        case {"tasks": list()}:
            names = cast("list[object]", cast("dict[str, object]", entry)["tasks"])
            return [str(name).split()[0] for name in names]
        case _:
            return []


def reached_from(project: Project, start: str) -> frozenset[str]:
    """Return every task *start* runs, directly or through other tasks, and itself."""

    def visit(seen: frozenset[str], name: str) -> frozenset[str]:
        return (
            seen
            if name in seen
            else reduce(visit, task_references(project, name), seen | {name})
        )

    return visit(frozenset(), start)


def _depends(project: Project, name: str) -> list[str]:
    if name in project.file_tasks:
        found = re.findall(
            r"#\s*MISE\s+depends\s*=\s*\[([^\]]*)\]",
            project.file_tasks[name],
        )
        return [item.strip().strip("\"'") for text in found for item in text.split(",")]
    depends = project.tasks.get(name, {}).get("depends", [])
    return [depends] if isinstance(depends, str) else cast("list[str]", depends)


def task_commands(task: Mapping[str, object]) -> list[str]:
    """Return the commands *task* runs itself, leaving out the tasks it runs."""
    return [entry for entry in _run_entries(task) if isinstance(entry, str)]


def pyproject_line(project: Project, key: str) -> int:
    """Return the line of `pyproject.toml` setting *key*, or 1."""
    pattern = re.compile(rf"^\s*\"?{re.escape(key)}\"?\s*=")
    return next(
        (
            number
            for number, line in enumerate(project.pyproject_lines, start=1)
            if pattern.match(line)
        ),
        1,
    )


def table_line(project: Project, name: str) -> int:
    """Return the line of `pyproject.toml` opening table *name*, or 1."""
    header = f"[{name}]"
    return next(
        (
            number
            for number, line in enumerate(project.pyproject_lines, start=1)
            if line.strip() == header
        ),
        1,
    )
