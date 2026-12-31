"""The project's mise tasks: their bodies, and the file tasks (mise.md)."""

import re
import shlex
from collections.abc import Iterable, Sequence
from pathlib import Path

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import (
    AddAfterHeader,
    MakeExecutable,
    SetShebang,
)
from iglootools.standards.setup.lookup import task_commands, task_line
from iglootools.standards.setup.model import (
    EXECUTABLE_MODE,
    MISE_TASKS,
    MISE_TOML,
    Project,
    table,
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


VENV_TOOLS = frozenset(
    {"ruff", "ty", "pytest", "lint-imports", "deadcode", "iglootools", "python"},
)
"""Commands from the project's environment, run through `uv run --no-sync`."""


_SPLIT = re.compile(r"&&|\|\||[;|]")


_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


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
