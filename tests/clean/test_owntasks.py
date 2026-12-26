from collections.abc import Sequence
from pathlib import Path

from iglootools.clean.owntasks import run_own_tasks


def test_every_task_runs_and_those_that_failed_are_returned(tmp_path: Path) -> None:
    calls: list[Sequence[str]] = []

    def delegate(command: Sequence[str], _directory: Path) -> int:
        calls.append(command)
        return 1 if "a" in command else 0

    def run(*, dry_run: bool) -> list[str]:
        return run_own_tasks(tmp_path, ["a", "b"], dry_run=dry_run, delegate=delegate)

    assert run(dry_run=True) == ["a"]
    assert run(dry_run=False) == ["a"]
    assert calls == [
        ["mise", "run", "a", "--dry-run"],
        ["mise", "run", "b", "--dry-run"],
        ["mise", "run", "a"],
        ["mise", "run", "b"],
    ]
