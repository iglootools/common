"""Find a task or a key of a project's files, and the line it is on."""

import re
from collections.abc import Mapping
from typing import cast

from iglootools.standards.setup.model import Project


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


def _run_entries(task: Mapping[str, object]) -> list[object]:
    run = task.get("run", [])
    return cast("list[object]", run) if isinstance(run, list) else [run]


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
