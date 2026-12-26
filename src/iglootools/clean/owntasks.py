"""Running the mise tasks that delete what only the project knows about."""

from collections.abc import Sequence
from pathlib import Path

from iglootools.build.tasks import Delegate, passthrough, run_task


def run_own_tasks(
    root: Path,
    tasks: Sequence[str],
    *,
    dry_run: bool,
    delegate: Delegate = passthrough,
) -> list[str]:
    """
    Run every one of *tasks*, and return those that failed.

    With *dry_run*, each gets `--dry-run`, and only lists what it would delete.
    """
    options = ["--dry-run"] if dry_run else []
    return [
        task for task in tasks if run_task(root, task, options, delegate=delegate) != 0
    ]
