from collections.abc import Sequence
from pathlib import Path

import pytest

from iglootools.project.python import environment


def touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()


class Recorder:
    def __init__(self, status: int = 0, writes: str | None = None) -> None:
        self.calls: list[tuple[tuple[str, ...], Path]] = []
        self.status = status
        self.writes = writes

    def __call__(self, command: Sequence[str], directory: Path) -> int:
        self.calls.append((tuple(command), directory))
        if self.writes is not None:
            touch(directory, self.writes)
        return self.status


def test_build_empties_dist_first_and_reports_what_was_built(tmp_path: Path) -> None:
    touch(tmp_path, "dist/stale-0.1.whl")
    run = Recorder(writes="dist/pkg-1.0.whl")
    assert environment.build(tmp_path, run=run) == [tmp_path / "dist/pkg-1.0.whl"]
    assert run.calls == [(("uv", "build", "--sdist", "--wheel"), tmp_path)]


def test_a_failed_build_says_which_command_failed(tmp_path: Path) -> None:
    with pytest.raises(environment.EnvironmentCommandError) as raised:
        environment.build(tmp_path, run=Recorder(status=2))
    assert (raised.value.command, raised.value.status) == (
        ("uv", "build", "--sdist", "--wheel"),
        2,
    )


def test_reinstall_deletes_the_venv_then_reinstalls(tmp_path: Path) -> None:
    touch(tmp_path, ".venv/bin/python")
    run = Recorder()
    environment.reinstall(tmp_path, run=run)
    assert not (tmp_path / ".venv").exists()
    assert run.calls == [(("mise", "deps", "install", "uv", "--force"), tmp_path)]
