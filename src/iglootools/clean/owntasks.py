"""Running the mise tasks that delete what only the project knows about."""

from collections.abc import Sequence
from pathlib import Path

from iglootools.build.tasks import Delegate, passthrough, run_task

LIST = "--dry-run"
"""The option with which an own task lists what it would delete."""
DELETE = "--yes"
"""The option with which it deletes, without asking again."""


def run_own_tasks(
    root: Path,
    tasks: Sequence[str],
    option: str,
    *,
    delegate: Delegate = passthrough,
) -> list[str]:
    """Run each of *tasks* with *option*, every one, and return those that failed."""
    return [
        task for task in tasks if run_task(root, task, [option], delegate=delegate) != 0
    ]
