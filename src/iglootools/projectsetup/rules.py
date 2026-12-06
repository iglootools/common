"""
The rules of the project-setup guidelines that a project's own files show broken.

Each rule reads the files git tracks at a project's root (`mise.toml`, the file tasks
under `mise-tasks/`, `pyproject.toml`, `.gitignore`, `renovate.json` and
`.claude/settings.json`) and returns findings as values, worded by the CLI. The rules
about workflows are in iglootools.githubworkflows.workflowrules, and jactionlint checks
the rest of a workflow.

A finding in a file with `#` comments is silenced as a workflow's is
(iglootools.ignorecomments), by a comment naming the rule and the reason:

    run = "ruff check ."  # iglootools: ignore=bare-tool <reason>

What differs between projects is read from the project, never configured: a Python
project, which builds a package, is one whose `pyproject.toml` has a `[build-system]`;
common is the one whose package is `iglootools`.
"""

import json
import re
import shlex
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast

from iglootools.common.plugin import PROJECT_PLUGINS
from iglootools.projectsetup import jsonc


class SetupRule(StrEnum):
    """A rule of the project-setup guidelines a project breaks."""

    TASK_MISSING = "task-missing"
    TASK_UNREACHED = "task-unreached"
    TASK_NAME = "task-name"
    MULTI_LINE_TASK = "multi-line-task"
    BARE_TOOL = "bare-tool"
    LOCK_UV_TASK = "lock-uv-task"
    PYTHON_VERSION = "python-version"
    BUILD_CONSTRAINTS = "build-constraints"
    PYRIGHT_CONFIG = "pyright-config"
    PATCHING_BAN = "patching-ban"
    IGNORE_IMPORTS_REASON = "ignore-imports-reason"
    GITIGNORE_ENTRY = "gitignore-entry"
    RENOVATE_PRESET = "renovate-preset"
    CLAUDE_PLUGIN = "claude-plugin"
    INVALID_IGNORE = "invalid-ignore"
    TOOLCHAIN_DEPENDENCY = "toolchain-dependency"
    UV_INTERPRETER = "uv-interpreter"
    DEPS_UV = "deps-uv"
    INSTALL_TASKS = "install-tasks"
    PYTEST_XDIST = "pytest-xdist"
    FORMAT_TOOLS = "format-tools"
    VERSIONING = "versioning"
    PACKAGING = "packaging"
    GIT_ENVIRONMENT = "git-environment"
    COMMUNITY_FILE = "community-file"
    DEMO_CAST = "demo-cast"
    IGLOOTOOLS_PIN = "iglootools-pin"
    DEPENDABOT_UV = "dependabot-uv"
    DEPENDABOT_VERSION_UPDATES = "dependabot-version-updates"
    FORMATTER_RECOMMENDED = "formatter-recommended"
    DEVCONTAINER_EXTENSIONS = "devcontainer-extensions"
    DEVCONTAINER_SETTINGS = "devcontainer-settings"


@dataclass(frozen=True)
class SetupFinding:
    """
    A broken rule, at a line of a file (1-based) relative to the project's root.

    *subject* is what the rule found (a task, a setting, an entry), and *expected*
    what it should be, when the rule knows.
    """

    path: Path
    line: int
    rule: SetupRule
    subject: str
    expected: str | None = None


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

FAMILIES = (
    ("lint-", "lint"),
    ("test-", "test"),
    ("fmt-", "fmt"),
    ("lock-", "lock"),
    ("lint-lock-", "lint-lock"),
)
"""Each family's prefix, and the task that runs every member (mise.md)."""

TOOLCHAIN_TASK = "lint-toolchain"
"""The task checking the tools the others run, which each of them depends on."""

LOCK_TASKS = {
    "mise.lock": ("lock-mise", "lint-lock-mise"),
    "uv.lock": ("lock-uv", "lint-lock-uv"),
    "pnpm-lock.yaml": ("lock-pnpm", "lint-lock-pnpm"),
}
"""The tasks regenerating and checking each lock file (mise.md)."""

WRITERS_BEFORE_TOOLCHAIN = frozenset({"lock"})
"""
Families that run without the toolchain check: lint-toolchain fails on a stale
environment, which regenerating a lock is how to fix.
"""

PREFLIGHT_WORKFLOW = ".github/workflows/preflight.yml"
SHELL_SUFFIXES = (".sh", ".bash")

OLD_TASK_NAMES = frozenset({"check", "check-all", "format", "test-all"})
"""Names a task had before the families; nobody finds a task under them."""

VENV_TOOLS = frozenset(
    {"ruff", "pyright", "pytest", "lint-imports", "deadcode", "iglootools", "python"},
)
"""Commands from the project's environment, run through `uv run --no-sync`."""

GITIGNORE_ENTRIES = (".DS_Store", ".iglootools/")
"""What every committed `.gitignore` lists (repository.md)."""

RENOVATE_PRESET = "github>iglootools/common//renovate/{name}"
PATCHING_APIS = ("unittest.mock", "pytest.MonkeyPatch")
"""The APIs ruff bans once the monkeypatch fixture is gone (python-tooling.md)."""

COMMON_PACKAGE = "iglootools"

_RUNS_GIT = re.compile(r"""[\[(]\s*["']git["']\s*,""")
_MISE_RUN = re.compile(r"\bmise run ([\w:-]+)")
_SPLIT = re.compile(r"&&|\|\||[;|]")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_FLOOR = re.compile(r">=\s*3\.(\d+)")
_CEILING = re.compile(r"<\s*3\.(\d+)")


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
    """Whether a tracked Python file runs git, as a command's first word."""
    name: str = ""
    """The name of the directory the project is checked out in."""
    dependabot: tuple[str, ...] | None = None
    """The lines of `.github/dependabot.yml`, None when there is none."""
    vscode_settings: object = None
    """`.vscode/settings.json`, read with its comments left out; None if absent."""
    vscode_settings_lines: tuple[str, ...] = ()
    vscode_extensions: object = None
    """`.vscode/extensions.json`, read as vscode_settings is."""
    devcontainer: object = None
    """`.devcontainer/devcontainer.json`, read as vscode_settings is."""
    devcontainer_lines: tuple[str, ...] = ()

    @property
    def tasks(self) -> Mapping[str, Mapping[str, object]]:
        """The tasks `mise.toml` defines, by name."""
        return cast("Mapping[str, Mapping[str, object]]", self.mise.get("tasks", {}))

    @property
    def is_python(self) -> bool:
        """Whether the project builds a package (python-tooling.md's opening)."""
        return self.pyproject is not None and "build-system" in self.pyproject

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


def read_project(root: Path, tracked: Iterable[str]) -> Project:
    """Read the files the rules check from the project at *root*; *tracked* by git."""
    tracked_paths = set(tracked)
    mise_text = _text(root / MISE_TOML) or ""
    pyproject_text = _text(root / PYPROJECT)
    gitignore_text = _text(root / GITIGNORE)
    task_dir = root / MISE_TASKS
    return Project(
        mise=tomllib.loads(mise_text),
        mise_lines=tuple(mise_text.splitlines()),
        file_tasks={
            path.relative_to(task_dir).as_posix().replace("/", ":"): text
            for path in sorted(task_dir.rglob("*"))
            if path.is_file() and (text := _text(path)) is not None
        }
        if task_dir.is_dir()
        else {},
        pyproject=tomllib.loads(pyproject_text) if pyproject_text is not None else None,
        pyproject_lines=tuple((pyproject_text or "").splitlines()),
        gitignore=tuple(gitignore_text.splitlines())
        if gitignore_text is not None
        else None,
        renovate=_json(root / RENOVATE),
        claude_settings=_json(root / CLAUDE_SETTINGS),
        claude_settings_tracked=CLAUDE_SETTINGS.as_posix() in tracked_paths,
        has_uv_lock=(root / "uv.lock").is_file(),
        directories=frozenset(p.name for p in root.iterdir() if p.is_dir()),
        tracked=frozenset(tracked_paths),
        conftest=_text(root / "tests" / "conftest.py"),
        runs_git=any(
            _RUNS_GIT.search(_text(root / path) or "")
            for path in sorted(tracked_paths)
            if path.endswith(".py")
        ),
        name=root.resolve().name,
        dependabot=tuple(text.splitlines())
        if (text := _text(root / DEPENDABOT)) is not None
        else None,
        vscode_settings=_jsonc(root / VSCODE_SETTINGS),
        vscode_settings_lines=_lines(root / VSCODE_SETTINGS),
        vscode_extensions=_jsonc(root / VSCODE_EXTENSIONS),
        devcontainer=_jsonc(root / DEVCONTAINER),
        devcontainer_lines=_lines(root / DEVCONTAINER),
    )


def _jsonc(path: Path) -> object:
    """Read *path* as JSON with comments; None when absent, {} when unreadable."""
    text = _text(path)
    if text is None:
        return None
    try:
        return jsonc.loads(text)
    except ValueError:
        return {}


def _lines(path: Path) -> tuple[str, ...]:
    return tuple((_text(path) or "").splitlines())


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError, IsADirectoryError, UnicodeDecodeError:
        return None


def _json(path: Path) -> Mapping[str, object] | None:
    text = _text(path)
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


# mise.md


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
        return [*_MISE_RUN.findall(project.file_tasks[name]), *_depends(project, name)]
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


def reached_from(project: Project, start: str) -> set[str]:
    """Return every task *start* runs, directly or through other tasks, and itself."""
    seen = {start}
    pending = [start]
    while pending:
        for reference in task_references(project, pending.pop()):
            if reference not in seen:
                seen.add(reference)
                pending.append(reference)
    return seen


def check_tasks(project: Project) -> list[SetupFinding]:
    """Check the task families, the required tasks, names, bodies and tool calls."""
    names = [*project.tasks, *project.file_tasks]
    return [
        *check_required_tasks(project, names),
        *check_families(project, names),
        *(
            SetupFinding(MISE_TOML, task_line(project, name), SetupRule.TASK_NAME, name)
            for name in names
            if name in OLD_TASK_NAMES or name.endswith("-check")
        ),
        *check_task_bodies(project),
        *check_lock_uv_task(project),
        *check_toolchain_dependency(project, names),
    ]


def required_tasks(project: Project) -> dict[str, str]:
    """
    Return the tasks *project* must have, each with the guideline that asks for it.

    Every project has the same commands, so the same `mise run` works in each; some
    come with what the project has: Python, a `uv.lock`, shell scripts, a workflow.
    """
    every = {
        "lint": "mise.md",
        "preflight": "mise.md",
        "preflight-quick": "mise.md",
        TOOLCHAIN_TASK: "mise.md",
        "fmt": "formatting.md",
        "fmt-dprint": "formatting.md",
        "fmt-rumdl": "formatting.md",
        "lint-fmt": "formatting.md",
        "lint-fmt-dprint": "formatting.md",
        "lint-markdown": "formatting.md",
        "lint-setup": "iglootools-cli.md",
        "lint-docs": "layout.md",
        "lint-commits": "git.md",
        "taskdocs": "mise.md",
        "lint-taskdocs": "mise.md",
    }
    ci = {"ci-preflight": "mise.md"} if PREFLIGHT_WORKFLOW in project.tracked else {}
    shell = (
        {"lint-shell": "mise.md"}
        if any(
            path.endswith(SHELL_SUFFIXES) or path.startswith(f"{MISE_TASKS}/")
            for path in project.tracked
        )
        else {}
    )
    uv = (
        {"install": "python-tooling.md", "reinstall": "python-tooling.md"}
        if project.is_python and project.has_uv_lock
        else {}
    )
    python = (
        dict.fromkeys(
            (
                "fmt-ruff",
                "lint-fmt-ruff",
                "lint-ruff",
                "lint-types",
                "lint-boundaries",
                "lint-dead-code",
                "lint-python",
            ),
            "python-tooling.md",
        )
        if project.is_python
        else {}
    )
    locks = {
        task: "mise.md"
        for lockfile, tasks in LOCK_TASKS.items()
        if lockfile in project.tracked
        for task in tasks
    }
    return every | ci | shell | uv | python | locks


def check_required_tasks(project: Project, names: Sequence[str]) -> list[SetupFinding]:
    """Check that the required tasks exist, and that each runs what it must."""
    missing = [
        SetupFinding(MISE_TOML, 1, SetupRule.TASK_MISSING, name, expected=guideline)
        for name, guideline in required_tasks(project).items()
        if name not in names
    ]
    unreached = [
        SetupFinding(
            MISE_TOML,
            task_line(project, preflight),
            SetupRule.TASK_UNREACHED,
            needed,
            expected=preflight,
        )
        for preflight, needed in (
            ("preflight", "lint"),
            ("preflight-quick", "lint"),
            ("preflight", "test"),
            ("ci-preflight", "install"),
            ("ci-preflight", "preflight"),
        )
        if preflight in names
        and needed in names
        and needed not in reached_from(project, preflight)
    ]
    return [*missing, *unreached]


def check_families(project: Project, names: Sequence[str]) -> list[SetupFinding]:
    """
    Check that each family task runs every member of its family (mise.md).

    A `test` that runs the test runner itself runs every suite at once, as one
    invocation that starts its workers only once, so its members need not be its.
    """
    findings: list[SetupFinding] = []
    for prefix, family in FAMILIES:
        members = [name for name in names if name.startswith(prefix)]
        if not members:
            continue
        if family not in names:
            findings.append(
                SetupFinding(
                    MISE_TOML,
                    1,
                    SetupRule.TASK_MISSING,
                    family,
                    expected="mise.md",
                ),
            )
            continue
        if family == "test" and task_commands(project.tasks.get(family, {})):
            continue
        reached = reached_from(project, family)
        findings.extend(
            SetupFinding(
                MISE_TOML,
                task_line(project, member),
                SetupRule.TASK_UNREACHED,
                member,
                expected=family,
            )
            for member in members
            if member not in reached
        )
    return findings


def check_toolchain_dependency(
    project: Project,
    names: Sequence[str],
) -> list[SetupFinding]:
    """
    Check that each lint, fmt and test task running a command depends on lint-toolchain.

    The check then runs before the task even when it is called on its own, and a
    missing tool or stale environment is named, with its fix, before the task fails
    on it. A task that only runs other tasks gets the check through them.
    """
    if TOOLCHAIN_TASK not in names:
        return []
    return [
        SetupFinding(
            MISE_TOML,
            task_line(project, name),
            SetupRule.TOOLCHAIN_DEPENDENCY,
            name,
            expected=TOOLCHAIN_TASK,
        )
        for name in names
        if name != TOOLCHAIN_TASK
        and any(
            name == family or name.startswith(prefix)
            for prefix, family in FAMILIES
            if family not in WRITERS_BEFORE_TOOLCHAIN
        )
        and _runs_a_command(project, name)
        and TOOLCHAIN_TASK not in _depends(project, name)
    ]


def _runs_a_command(project: Project, name: str) -> bool:
    if name in project.file_tasks:
        return True
    return bool(task_commands(project.tasks.get(name, {})))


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


def check_task_bodies(project: Project) -> list[SetupFinding]:
    """Check that each `run` is one command, and calls the venv's tools through uv."""
    tools = VENV_TOOLS | set(table(project.pyproject, "project", "scripts"))
    findings: list[SetupFinding] = []
    for name, task in project.tasks.items():
        commands = task_commands(task)
        line = task_line(project, name)
        if len(commands) > 1 or any(_is_multi_line(command) for command in commands):
            findings.append(
                SetupFinding(MISE_TOML, line, SetupRule.MULTI_LINE_TASK, name),
            )
        findings.extend(
            SetupFinding(
                MISE_TOML,
                _run_line(project, line),
                SetupRule.BARE_TOOL,
                tool,
                expected=f"uv run --no-sync {tool}",
            )
            for command in commands
            for tool in bare_tools(command, tools)
        )
    return findings


def _run_line(project: Project, header: int) -> int:
    """Return the line of the `run =` under the task header at *header*, or *header*."""
    after = project.mise_lines[header:]
    return next(
        (
            header + offset
            for offset, line in enumerate(after, start=1)
            if line.lstrip().startswith("run")
        ),
        header,
    )


def _is_multi_line(command: str) -> bool:
    lines = [line for line in command.strip().splitlines() if line.strip()]
    return any(not line.rstrip().endswith("\\") for line in lines[:-1])


def bare_tools(command: str, tools: Iterable[str]) -> list[str]:
    """Return the tools of *tools* that *command* runs bare, not through `uv run`."""
    wanted = set(tools)
    found: list[str] = []
    for segment in _SPLIT.split(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        words = [word for word in words if not _ASSIGNMENT.match(word)]
        if words and words[0] in wanted:
            found.append(words[0])
    return found


def check_lock_uv_task(project: Project) -> list[SetupFinding]:
    """Check that a project with `uv.lock` checks it in `lint` (python-tooling.md)."""
    checks_lock = any(
        "uv lock --check" in command
        for task in project.tasks.values()
        for command in task_commands(task)
    )
    return (
        [SetupFinding(MISE_TOML, 1, SetupRule.LOCK_UV_TASK, "lint-lock-uv")]
        if project.has_uv_lock and not checks_lock
        else []
    )


# python-tooling.md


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


def check_python(project: Project) -> list[SetupFinding]:
    """Check the settings every Python project shares; nothing in any other."""
    if not project.is_python:
        return []
    return [
        *check_python_version(project),
        *check_build_constraints(project),
        *check_pyright(project),
        *check_patching_ban(project),
        *check_ignore_imports(project),
    ]


def check_python_version(project: Project) -> list[SetupFinding]:
    """
    Check that the four settings naming the Python version agree.

    `[tools] python` names the latest `3.L.Y`, `requires-python` is `>=3.F,<3.(L+1)`,
    and ruff's and pyright's targets name the floor `F`.
    """
    python = table(project.mise, "tools").get("python")
    latest = re.match(r"3\.(\d+)\.\d+$", str(python)) if python is not None else None
    requires = str(table(project.pyproject, "project").get("requires-python", ""))
    floor = _FLOOR.search(requires)
    ceiling = _CEILING.search(requires)
    ruff = table(project.pyproject, "tool", "ruff").get("target-version")
    pyright = table(project.pyproject, "tool", "pyright").get("pythonVersion")
    if latest is None:
        return [
            SetupFinding(MISE_TOML, 1, SetupRule.PYTHON_VERSION, f"python = {python}"),
        ]
    if floor is None or ceiling is None:
        return [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "requires-python"),
                SetupRule.PYTHON_VERSION,
                f"requires-python = {requires!r}",
                expected=f">=3.F,<3.{int(latest[1]) + 1}",
            ),
        ]
    low, top = floor[1], int(latest[1]) + 1
    wanted = (
        ("requires-python", int(ceiling[1]), top, f">=3.{low},<3.{top}"),
        ("target-version", ruff, f"py3{low}", f"py3{low}"),
        ("pythonVersion", pyright, f"3.{low}", f"3.{low}"),
    )
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, key),
            SetupRule.PYTHON_VERSION,
            key,
            expected=expected,
        )
        for key, value, right, expected in wanted
        if value != right
    ]


def check_build_constraints(project: Project) -> list[SetupFinding]:
    """Check that the build backend is pinned in `build-constraint-dependencies`."""
    backend = str(table(project.pyproject, "build-system").get("build-backend", ""))
    name = backend.split(".", maxsplit=1)[0]
    pins = cast(
        "list[str]",
        table(project.pyproject, "tool", "uv").get(
            "build-constraint-dependencies",
            [],
        ),
    )
    return (
        []
        if not name or any(pin.startswith(f"{name}==") for pin in pins)
        else [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "build-backend"),
                SetupRule.BUILD_CONSTRAINTS,
                name,
            ),
        ]
    )


def check_pyright(project: Project) -> list[SetupFinding]:
    """Check pyright's strict mode, stale-ignore check, venv, and what it includes."""
    pyright = table(project.pyproject, "tool", "pyright")
    include = cast("list[str]", pyright.get("include", []))
    wanted = {
        "typeCheckingMode": "strict",
        "reportUnnecessaryTypeIgnoreComment": "error",
        # ide.md › Pin the venv for pyright in [tool.pyright].
        "venvPath": ".",
        "venv": ".venv",
    }
    return [
        *(
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, key),
                SetupRule.PYRIGHT_CONFIG,
                f"{key} = {pyright.get(key)!r}",
                expected=repr(value),
            )
            for key, value in wanted.items()
            if pyright.get(key) != value
        ),
        *(
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "include"),
                SetupRule.PYRIGHT_CONFIG,
                f"include = {include!r}",
                expected=directory,
            )
            for directory in ("src", "tests")
            if directory in project.directories and directory not in include
        ),
    ]


def check_patching_ban(project: Project) -> list[SetupFinding]:
    """Check that ruff bans the APIs that patch (python-tooling.md)."""
    banned = table(project.pyproject, "tool", "ruff", "lint", "flake8-tidy-imports")
    apis = cast("Mapping[str, object]", banned.get("banned-api", {}))
    return [
        SetupFinding(PYPROJECT, 1, SetupRule.PATCHING_BAN, api)
        for api in PATCHING_APIS
        if api not in apis
    ]


def check_ignore_imports(project: Project) -> list[SetupFinding]:
    """Check that each `ignore_imports` entry gives its reason in a comment."""
    findings: list[SetupFinding] = []
    inside = False
    lines = project.pyproject_lines
    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("ignore_imports"):
            inside = not stripped.endswith("]")
            continue
        if not inside:
            if stripped.startswith("unmatched_ignore_imports_alerting") and (
                '"error"' not in stripped
            ):
                findings.append(
                    SetupFinding(
                        PYPROJECT,
                        number,
                        SetupRule.IGNORE_IMPORTS_REASON,
                        stripped,
                        expected='"error"',
                    ),
                )
            continue
        if stripped.startswith("]"):
            inside = False
            continue
        if (
            stripped.startswith('"')
            and "#" not in stripped
            and not _explained(lines, number)
        ):
            findings.append(
                SetupFinding(
                    PYPROJECT,
                    number,
                    SetupRule.IGNORE_IMPORTS_REASON,
                    stripped.rstrip(","),
                ),
            )
    return findings


def _explained(lines: Sequence[str], number: int) -> bool:
    """
    Whether the entry at *number* sits under a comment, alone or heading its group.

    The entries between it and the comment are the group the comment explains.
    """
    for line in reversed(lines[: number - 1]):
        stripped = line.strip()
        if stripped.startswith("#"):
            return True
        if not stripped.startswith('"'):
            return False
    return False


# repository.md, dependency-automation.md, claude-code.md


def check_gitignore(project: Project) -> list[SetupFinding]:
    """Check that the committed `.gitignore` lists what every project ignores."""
    entries = {line.strip().rstrip("/") for line in project.gitignore or ()}
    return [
        SetupFinding(GITIGNORE, 1, SetupRule.GITIGNORE_ENTRY, entry)
        for entry in GITIGNORE_ENTRIES
        if entry.rstrip("/") not in entries
    ]


def check_renovate(project: Project) -> list[SetupFinding]:
    """
    Check that `renovate.json` extends the shared presets, pinned to a release.

    `base` in every project, `python` too in a Python project. Common extends its own
    presets at the branch it is on, so its are not pinned.
    """
    if project.renovate is None:
        return [SetupFinding(RENOVATE, 1, SetupRule.RENOVATE_PRESET, "renovate.json")]
    extends = cast("list[str]", project.renovate.get("extends", []))
    wanted = ["base", "python"] if project.is_python else ["base"]
    findings: list[SetupFinding] = []
    for name in wanted:
        preset = RENOVATE_PRESET.format(name=name)
        found = [entry for entry in extends if entry.split("#")[0] == preset]
        if not found:
            findings.append(
                SetupFinding(RENOVATE, 1, SetupRule.RENOVATE_PRESET, preset),
            )
        elif not project.is_common and not any("#v" in entry for entry in found):
            findings.append(
                SetupFinding(
                    RENOVATE,
                    1,
                    SetupRule.RENOVATE_PRESET,
                    found[0],
                    expected=f"{preset}#v<version>",
                ),
            )
    return findings


def check_claude(project: Project) -> list[SetupFinding]:
    """
    Check that `.claude/settings.json` is committed and enables the project plugins.

    Every project that contains or manages Python code enables each of PROJECT_PLUGINS
    (claude-code.md).
    """
    plugins = cast(
        "Mapping[str, object]",
        (project.claude_settings or {}).get("enabledPlugins", {}),
    )
    return [
        *(
            [
                SetupFinding(
                    CLAUDE_SETTINGS,
                    1,
                    SetupRule.CLAUDE_PLUGIN,
                    "is untracked: commit it, so everyone who clones gets the plugins",
                ),
            ]
            if project.claude_settings is not None
            and not project.claude_settings_tracked
            else []
        ),
        *(
            SetupFinding(
                CLAUDE_SETTINGS,
                1,
                SetupRule.CLAUDE_PLUGIN,
                f"does not enable {name}: run `claude plugin install {name} --scope"
                " project`, or let `iglootools repo adopt-common` add it",
            )
            for name in PROJECT_PLUGINS
            if project.manages_python and plugins.get(name) is not True
        ),
    ]
