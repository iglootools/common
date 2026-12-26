from collections.abc import Sequence
from pathlib import Path

from iglootools.clean.owntasks import LIST, run_own_tasks


def test_every_task_runs_and_those_that_failed_are_returned(tmp_path: Path) -> None:
    calls: list[Sequence[str]] = []

    def delegate(command: Sequence[str], _directory: Path) -> int:
        calls.append(command)
        return 1 if "a" in command else 0

    assert run_own_tasks(tmp_path, ["a", "b"], LIST, delegate=delegate) == ["a"]
    assert calls == [
        ["mise", "run", "a", "--dry-run"],
        ["mise", "run", "b", "--dry-run"],
    ]
