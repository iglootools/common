"""The project's mise tasks: their names, their bodies, and the file tasks (mise.md)."""

import re
import shlex
from collections.abc import Iterable, Sequence
from pathlib import Path

from iglootools.projectsetup.fixes import (
    AddAfterHeader,
    MakeExecutable,
    SetShebang,
)
from iglootools.projectsetup.model import (
    EXECUTABLE_MODE,
    MISE_TASKS,
    MISE_TOML,
    PREFLIGHT_WORKFLOW,
    Project,
    SetupFinding,
    SetupRule,
    reached_from,
    table,
    task_commands,
    task_line,
)

BASH_SHEBANG = "#!/usr/bin/env bash"


_SHELL_SHEBANG = re.compile(r"^#!.*\b(?:ba)?sh\b")


STRICT_MODE = "set -euo pipefail"


_STRICT_MODE = re.compile(r"^\s*set\s+-(?=\w*e)(?=\w*u)\w*o\s+pipefail\b", re.MULTILINE)


def check_file_tasks(project: Project) -> list[SetupFinding]:
    """
    Check that each file task is executable, and a shell one runs strict bash.

    mise silently ignores a file task that is not executable: the task vanishes.
    """
    prefix = f"{MISE_TASKS.as_posix()}/"
    return [
        finding
        for path in sorted(project.tracked)
        if path.startswith(prefix)
        for finding in (
            *_mode_findings(project, path),
            *_shell_findings(
                path,
                project.file_tasks.get(path.removeprefix(prefix).replace("/", ":"), ""),
            ),
        )
    ]


def _mode_findings(project: Project, path: str) -> list[SetupFinding]:
    return (
        []
        if path in project.executables
        else [
            SetupFinding(
                Path(path),
                1,
                SetupRule.FILE_TASK,
                "mode",
                expected=EXECUTABLE_MODE,
                fix=MakeExecutable(),
            ),
        ]
    )


def _shell_findings(path: str, text: str) -> list[SetupFinding]:
    first = text.splitlines()[0] if text else ""
    if not _SHELL_SHEBANG.match(first):
        return []
    return [
        *(
            [
                SetupFinding(
                    Path(path),
                    1,
                    SetupRule.FILE_TASK,
                    first,
                    expected=BASH_SHEBANG,
                    fix=SetShebang(BASH_SHEBANG),
                ),
            ]
            if first.strip() != BASH_SHEBANG
            else []
        ),
        *(
            []
            if _STRICT_MODE.search(text)
            else [
                SetupFinding(
                    Path(path),
                    1,
                    SetupRule.FILE_TASK,
                    "no strict mode",
                    expected=STRICT_MODE,
                    fix=AddAfterHeader(STRICT_MODE),
                ),
            ]
        ),
    ]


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


OLD_TASK_NAMES = frozenset({"check", "check-all", "format", "test-all"})
"""Names a task had before the families; nobody finds a task under them."""


VENV_TOOLS = frozenset(
    {"ruff", "ty", "pytest", "lint-imports", "deadcode", "iglootools", "python"},
)
"""Commands from the project's environment, run through `uv run --no-sync`."""


_SPLIT = re.compile(r"&&|\|\||[;|]")


_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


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
