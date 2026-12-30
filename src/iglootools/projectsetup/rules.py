"""
The rules of the project-setup guidelines that a project's own files show broken.

Each rule reads the files git tracks at a project's root (`mise.toml`, the file tasks
under `mise-tasks/`, `pyproject.toml`, `.gitignore`, `renovate.json` and
`.claude/settings.json`) and returns findings as values, worded by the CLI. The rules
about workflows are in iglootools.githubworkflows.workflowrules, and arbitre checks
the rest of a workflow.

A finding in a file with `#` comments is silenced as a workflow's is
(iglootools.ignorecomments), by a comment naming the rule and the reason:

    run = "ruff check ."  # iglootools: ignore=bare-tool <reason>

What differs between projects is read from the project, never configured: a Python
project is one whose `pyproject.toml` has a `[build-system]`, or a uv workspace, whose
members are packages; only the first can publish one; common is the one whose package
is `iglootools`.
"""

import json
import re
import shlex
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum, auto
from functools import reduce
from itertools import accumulate
from pathlib import Path
from typing import cast

from iglootools import jsonc
from iglootools.claude.plugin import PROJECT_PLUGINS, RETIRED_PLUGINS
from iglootools.project import builds_package, has_python_package
from iglootools.projectsetup.fixes import (
    AddItem,
    AddLine,
    EnablePlugins,
    Fix,
    MoveToTy,
    ReplaceItem,
    SetValue,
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

FAMILIES = (
    ("lint-", "lint"),
    ("test-", "test"),
    ("fmt-", "fmt"),
    ("lock-", "lock"),
)
"""
Each family's task prefix, and the family command that runs the project's own members.

A project's own task of a family runs with it only when `[tool.iglootools.tasks]`
lists it (mise.md › Run the checks through iglootools).
"""

GENERATED_BEGIN = "# BEGIN IGLOOTOOLS TASKS"
GENERATED_END = "# END IGLOOTOOLS TASKS"
_TASK_HEADER = re.compile(r'^\[tasks\.(?P<quote>"?)(?P<name>[\w.:-]+)(?P=quote)\]\s*$')

PREFLIGHT_WORKFLOW = ".github/workflows/preflight.yml"

OLD_TASK_NAMES = frozenset({"check", "check-all", "format", "test-all"})
"""Names a task had before the families; nobody finds a task under them."""

VENV_TOOLS = frozenset(
    {"ruff", "ty", "pytest", "lint-imports", "deadcode", "iglootools", "python"},
)
"""Commands from the project's environment, run through `uv run --no-sync`."""

GITIGNORE_ENTRIES = (
    ".DS_Store",
    ".iglootools/",
    ".claude/worktrees/",
    ".claude/settings.local.json",
    "mise.local.toml",
)
"""What every committed `.gitignore` lists (repository.md)."""
MISE_TOOLS_ENTRY = ".vscode/mise-tools/"
"""What a project committing `.vscode/settings.json` ignores too (ide.md)."""
VENV_ENTRY = ".venv/"
"""What a project with a `uv.lock` ignores too (iglootools-cli.md)."""
BYTECODE_ENTRY = "__pycache__/"
"""What a Python project ignores too (repository.md)."""

RENOVATE_PRESET = "github>iglootools/common//renovate/{name}"
PATCHING_APIS = ("unittest.mock", "pytest.MonkeyPatch")
"""The APIs ruff bans once the monkeypatch fixture is gone (python-tooling.md)."""
PATCHING_ADVICE = (
    "Inject a fake through a parameter instead of patching (testing.md, Patch only in"
    " the three documented cases)."
)
"""What ruff says where one of PATCHING_APIS is used."""
RUFF_LINT = ("tool", "ruff", "lint")

COMMON_PACKAGE = "iglootools"
_COMMON_RELEASE = re.compile(
    r"^iglootools @ git\+https://github\.com/iglootools/common@v(?P<version>[\d.]+)$",
)

_RUNS_GIT = re.compile(r"""[\[(]\s*["']git["']\s*,""")
_MISE_RUN = re.compile(r"\bmise run ([\w:-]+)")
_SPLIT = re.compile(r"&&|\|\||[;|]")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_FLOOR = re.compile(r">=\s*3\.(\d+)")
_CEILING = re.compile(r"<\s*3\.(\d+)")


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
            return line.startswith(GENERATED_BEGIN) or (
                inside and not line.startswith(GENERATED_END)
            )

        _, *inside = accumulate(self.mise_lines, is_inside, initial=False)
        return frozenset(
            match["name"]
            for line, generated in zip(self.mise_lines, inside, strict=True)
            if generated and (match := _TASK_HEADER.match(line)) is not None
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


def reached_from(project: Project, start: str) -> frozenset[str]:
    """Return every task *start* runs, directly or through other tasks, and itself."""

    def visit(seen: frozenset[str], name: str) -> frozenset[str]:
        return (
            seen
            if name in seen
            else reduce(visit, task_references(project, name), seen | {name})
        )

    return visit(frozenset(), start)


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
    ]


def required_tasks(project: Project) -> dict[str, str]:
    """
    Return the tasks *project* must have, each with the guideline that asks for it.

    The checks' tasks are generated (mise.md › Run the checks through iglootools), so
    these are the ones a project writes, and the generated ones it is lost without.
    """
    every = {
        "preflight": "mise.md",
        "preflight-quick": "mise.md",
        "lint": "mise.md",
        "fmt": "formatting.md",
        "mise-tasks": "mise.md",
        "taskdocs": "mise.md",
    }
    ci = (
        {"ci-preflight": "mise.md"}
        if PREFLIGHT_WORKFLOW in project.tracked and not _splits_preflight(project)
        else {}
    )
    uv = (
        {"install": "python-tooling.md", "reinstall": "python-tooling.md"}
        if project.is_python and project.has_uv_lock
        else {}
    )
    return every | ci | uv


def _splits_preflight(project: Project) -> bool:
    """
    Whether CI runs preflight as several jobs, rather than one `ci-preflight`.

    mise.md › Give each workflow job one ci-* task allows it: a `ci-*` task other than
    `ci-preflight` then reaches `preflight` or `preflight-quick`, and the others run
    what the preflight leaves out.
    """
    return any(
        {"preflight", "preflight-quick"} & reached_from(project, name)
        for name in project.tasks
        if name.startswith("ci-") and name != "ci-preflight"
    )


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
    Check that each of the project's own family tasks runs with its family.

    The family command runs iglootools' checks and the tasks `[tool.iglootools.tasks]`
    lists, so an own `lint-*`, `fmt-*`, `test-*` or `lock-*` task left out of it would
    run only when called by name (mise.md › Run the checks through iglootools).
    """
    generated = project.generated
    return [
        SetupFinding(
            MISE_TOML,
            task_line(project, name),
            SetupRule.TASK_UNREACHED,
            name,
            expected=f"[tool.iglootools.tasks] {family}",
        )
        for name in names
        if name not in generated
        for prefix, family in FAMILIES
        if name.startswith(prefix)
        and name not in project.own_tasks(family)
        and not (family == "test" and name in project.own_tasks("test-quick"))
    ]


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
    return [
        finding
        for name, task in project.tasks.items()
        if name not in project.generated
        for finding in _task_body_findings(project, name, task_commands(task), tools)
    ]


def _task_body_findings(
    project: Project,
    name: str,
    commands: Sequence[str],
    tools: Iterable[str],
) -> list[SetupFinding]:
    line = task_line(project, name)
    multi_line = len(commands) > 1 or any(_is_multi_line(c) for c in commands)
    return [
        *(
            [SetupFinding(MISE_TOML, line, SetupRule.MULTI_LINE_TASK, name)]
            if multi_line
            else []
        ),
        *(
            SetupFinding(
                MISE_TOML,
                _run_line(project, line),
                SetupRule.BARE_TOOL,
                tool,
                expected=f"uv run --no-sync {tool}",
            )
            for command in commands
            for tool in bare_tools(command, tools)
        ),
    ]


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
    programs = [_program(segment) for segment in _SPLIT.split(command)]
    return [program for program in programs if program in wanted]


def _program(segment: str) -> str | None:
    """Return the program a command *segment* runs, after its variables, if any."""
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    return next((word for word in words if not _ASSIGNMENT.match(word)), None)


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
        *(check_build_hashes(project) if project.builds_package else []),
        *check_ty(project),
        *check_patching_ban(project),
        *check_ignore_imports(project),
    ]


def check_python_version(project: Project) -> list[SetupFinding]:
    """
    Check that the four settings naming the Python version agree.

    `[tools] python` names the latest `3.L.Y`, `requires-python` is `>=3.F,<3.(L+1)`,
    and ruff's target names the floor `F`, as ty's does when it is set at all: ty
    takes the floor from `requires-python` otherwise.
    """
    python = table(project.mise, "tools").get("python")
    latest = re.match(r"3\.(\d+)\.\d+$", str(python)) if python is not None else None
    requires = str(table(project.pyproject, "project").get("requires-python", ""))
    floor = _FLOOR.search(requires)
    ceiling = _CEILING.search(requires)
    ruff = table(project.pyproject, "tool", "ruff").get("target-version")
    ty = table(project.pyproject, "tool", "ty", "environment").get("python-version")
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
        (("project", "requires-python"), int(ceiling[1]), top, f">=3.{low},<3.{top}"),
        (("tool", "ruff", "target-version"), ruff, f"py3{low}", f"py3{low}"),
        *(
            [
                (
                    ("tool", "ty", "environment", "python-version"),
                    ty,
                    f"3.{low}",
                    f"3.{low}",
                ),
            ]
            if ty is not None
            else []
        ),
    )
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, keys[-1]),
            SetupRule.PYTHON_VERSION,
            keys[-1],
            expected=expected,
            fix=SetValue(keys, expected),
        )
        for keys, value, right, expected in wanted
        if value != right
    ]


MEMBER_BACKEND = "hatchling.build"
"""What builds a workspace member (iglootools-cli.md › Set the package up)."""


def check_build_constraints(project: Project) -> list[SetupFinding]:
    """
    Check that the build backend is pinned in `build-constraint-dependencies`.

    Without a package of its own, the project's workspace members have one, built with
    the backend that iglootools-cli.md gives them.
    """
    backend = str(
        table(project.pyproject, "build-system").get("build-backend", "")
        if project.builds_package
        else MEMBER_BACKEND,
    )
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


def check_build_hashes(project: Project) -> list[SetupFinding]:
    """Check that the build constraints are committed with their hashes."""
    pins = table(project.pyproject, "tool", "uv").get("build-constraint-dependencies")
    return (
        [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "build-constraint-dependencies"),
                SetupRule.BUILD_HASHES,
                "build-constraints.txt",
            ),
        ]
        if pins and "build-constraints.txt" not in project.tracked
        else []
    )


TY_SETTINGS: tuple[tuple[str, str, object], ...] = (
    ("rules", "all", "error"),
    ("analysis", "respect-type-ignore-comments", False),
    ("terminal", "error-on-warning", True),
    # ide.md › Pin the venv for ty in [tool.ty.environment].
    ("environment", "python", ".venv"),
)
"""Each `[tool.ty.<table>]` setting python-tooling.md asks for, with its value."""


def check_ty(project: Project) -> list[SetupFinding]:
    """
    Check ty's settings, what it includes, and that no `[tool.pyright]` is left.

    Every rule is an error, only ty's own suppressions count, a warning fails the
    run, the venv is pinned, and `src` and `tests` are checked where they exist.
    """
    include = cast(
        "list[str]",
        table(project.pyproject, "tool", "ty", "src").get("include", []),
    )
    tools = table(project.pyproject, "tool")
    move = MoveToTy() if "pyright" in tools and "ty" not in tools else None
    return [
        *(
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, key),
                SetupRule.TY_CONFIG,
                f"[tool.ty.{name}] {key} = {found!r}",
                expected=repr(value),
                fix=move or SetValue(("tool", "ty", name, key), value),
            )
            for name, key, value in TY_SETTINGS
            if (found := table(project.pyproject, "tool", "ty", name).get(key)) != value
        ),
        *(
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "include"),
                SetupRule.TY_CONFIG,
                f"[tool.ty.src] include = {include!r}",
                expected=repr(directory),
                fix=move or AddItem(("tool", "ty", "src", "include"), directory),
            )
            for directory in ("src", "tests")
            if directory in project.directories and directory not in include
        ),
        *(
            [
                SetupFinding(
                    PYPROJECT,
                    _table_line(project, "tool.pyright"),
                    SetupRule.TY_CONFIG,
                    "[tool.pyright]",
                    expected="its settings in [tool.ty]",
                    fix=move,
                ),
            ]
            if table(project.pyproject, "tool", "pyright")
            else []
        ),
    ]


def _table_line(project: Project, name: str) -> int:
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


def check_patching_ban(project: Project) -> list[SetupFinding]:
    """Check that ruff bans the APIs that patch (python-tooling.md)."""
    banned = table(project.pyproject, "tool", "ruff", "lint", "flake8-tidy-imports")
    apis = cast("Mapping[str, object]", banned.get("banned-api", {}))
    return [
        SetupFinding(
            PYPROJECT,
            1,
            SetupRule.PATCHING_BAN,
            api,
            fix=SetValue(
                (*RUFF_LINT, "flake8-tidy-imports", "banned-api", api),
                {"msg": PATCHING_ADVICE},
            ),
        )
        for api in PATCHING_APIS
        if api not in apis
    ]


def check_ignore_imports(project: Project) -> list[SetupFinding]:
    """Check that each `ignore_imports` entry gives its reason in a comment."""
    lines = [line.strip() for line in project.pyproject_lines]

    def is_inside(inside: bool, line: str) -> bool:  # noqa: FBT001 -- accumulate passes it positionally
        if line.startswith("ignore_imports"):
            return not line.endswith("]")
        return inside and not line.startswith("]")

    _, *inside = accumulate(lines, is_inside, initial=False)
    return [
        finding
        for number, (line, listed) in enumerate(
            zip(lines, inside, strict=True),
            start=1,
        )
        for finding in (
            _unexplained_entry(lines, number, line)
            if listed
            else _lenient_alerting(number, line)
        )
    ]


def _unexplained_entry(
    lines: Sequence[str],
    number: int,
    line: str,
) -> list[SetupFinding]:
    explained = "#" in line or _explained(lines, number)
    return (
        [
            SetupFinding(
                PYPROJECT,
                number,
                SetupRule.IGNORE_IMPORTS_REASON,
                line.rstrip(","),
            ),
        ]
        if line.startswith('"') and not explained
        else []
    )


def _lenient_alerting(number: int, line: str) -> list[SetupFinding]:
    return (
        [
            SetupFinding(
                PYPROJECT,
                number,
                SetupRule.IGNORE_IMPORTS_REASON,
                line,
                expected='"error"',
            ),
        ]
        if line.startswith("unmatched_ignore_imports_alerting")
        and '"error"' not in line
        else []
    )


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
    """
    Check that the committed `.gitignore` lists what every project ignores.

    And `.vscode/mise-tools/` where `.vscode/settings.json` is committed, `.venv/`
    where there is a `uv.lock`, and `__pycache__/` in a Python project.
    """
    entries = {line.strip().strip("/") for line in project.gitignore or ()}
    wanted = (
        *GITIGNORE_ENTRIES,
        *([MISE_TOOLS_ENTRY] if VSCODE_SETTINGS.as_posix() in project.tracked else []),
        *([VENV_ENTRY] if project.has_uv_lock else []),
        *([BYTECODE_ENTRY] if project.is_python else []),
    )
    return [
        SetupFinding(
            GITIGNORE,
            1,
            SetupRule.GITIGNORE_ENTRY,
            entry,
            fix=AddLine(entry),
        )
        for entry in wanted
        if entry.strip("/") not in entries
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
    return [
        finding
        for name in wanted
        for finding in _preset_findings(
            RENOVATE_PRESET.format(name=name),
            extends,
            pinned=not project.is_common,
            release=_common_release(project),
        )
    ]


def _common_release(project: Project) -> str | None:
    """Return the release of common the dev dependencies pin, None without one."""
    group = table(project.pyproject, "dependency-groups").get("dev", [])
    return next(
        (
            match["version"]
            for entry in cast("list[object]", group)
            if (match := _COMMON_RELEASE.match(str(entry))) is not None
        ),
        None,
    )


def _preset_findings(
    preset: str,
    extends: Sequence[str],
    *,
    pinned: bool,
    release: str | None,
) -> list[SetupFinding]:
    found = [entry for entry in extends if entry.split("#")[0] == preset]
    wanted = (
        preset
        if not pinned
        else f"{preset}#v{release}"
        if release is not None
        else None
    )
    if not found:
        return [
            SetupFinding(
                RENOVATE,
                1,
                SetupRule.RENOVATE_PRESET,
                preset,
                fix=AddItem(("extends",), wanted) if wanted is not None else None,
            ),
        ]
    if not pinned or any("#v" in entry for entry in found):
        return []
    return [
        SetupFinding(
            RENOVATE,
            1,
            SetupRule.RENOVATE_PRESET,
            found[0],
            expected=f"{preset}#v<version>",
            fix=ReplaceItem(("extends",), found[0], wanted)
            if wanted is not None
            else None,
        ),
    ]


def check_claude(project: Project) -> list[SetupFinding]:
    """
    Check that `.claude/settings.json` is committed and enables the project plugins.

    Every project that contains or manages Python code enables each of PROJECT_PLUGINS
    (claude-code.md), and no project enables one of RETIRED_PLUGINS.
    """
    plugins = cast(
        "Mapping[str, object]",
        (project.claude_settings or {}).get("enabledPlugins", {}),
    )
    fix = EnablePlugins(PROJECT_PLUGINS if project.manages_python else ())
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
                fix=fix,
            )
            for name in PROJECT_PLUGINS
            if project.manages_python and plugins.get(name) is not True
        ),
        *(
            SetupFinding(
                CLAUDE_SETTINGS,
                1,
                SetupRule.CLAUDE_PLUGIN,
                f"enables {name}, which {', '.join(PROJECT_PLUGINS)} replaces: remove"
                " it, or let `iglootools repo adopt-common` do so",
                fix=fix,
            )
            for name in RETIRED_PLUGINS
            if plugins.get(name) is True
        ),
    ]
