"""Building and reinstalling a uv project."""

import shutil
import subprocess
from collections.abc import Callable, Sequence
from enum import StrEnum, auto
from pathlib import Path

type Run = Callable[[Sequence[str], Path], int]
"""Runs a command in a directory, output going to the terminal; returns its status."""

BUILD_CONSTRAINTS = "build-constraints.txt"
"""The build constraints with their hashes, which `repo checks lock build` writes."""


class EnvironmentErrorKind(StrEnum):
    """How an environment command failed."""

    COMMAND_FAILED = auto()


class EnvironmentCommandError(RuntimeError):
    """A build or environment command exited non-zero: the command and its status."""

    def __init__(self, command: Sequence[str], status: int) -> None:
        """Build the error from the command and its exit status."""
        super().__init__(f"{' '.join(command)} exited with {status}")
        self.kind = EnvironmentErrorKind.COMMAND_FAILED
        self.command = tuple(command)
        self.status = status


def run_in(command: Sequence[str], directory: Path) -> int:
    """Run *command* in *directory*, output to the terminal; return its exit status."""
    return subprocess.run(command, cwd=directory, check=False).returncode


def build(root: Path, run: Run = run_in) -> list[Path]:
    """
    Build the sdist and wheel into an emptied dist/; returns what was built.

    dist/ is emptied first: `uv build` does not clear it, and the PyPI publish action
    uploads everything it finds there, so a leftover artifact would be published with
    the current one. --sdist --wheel builds both from source; plain `uv build` would
    build the wheel from the sdist, which is also correct, since hatchling writes the
    resolved version into the sdist's PKG-INFO, but is one round-trip through generated
    metadata more.

    Where build-constraints.txt exists, the build backend is installed only if each file
    matches a hash there (python-tooling.md › Check the published build's backend
    against hashes).
    """
    dist = root / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    hashes = (
        ["--require-hashes", "--build-constraints", BUILD_CONSTRAINTS]
        if (root / BUILD_CONSTRAINTS).is_file()
        else []
    )
    _check(["uv", "build", "--sdist", "--wheel", *hashes], root, run)
    return sorted(dist.iterdir()) if dist.exists() else []


def reinstall(root: Path, run: Run = run_in) -> None:
    """
    Delete .venv and recreate it from the lock.

    `uv sync` is exact and UV_PYTHON pins the interpreter, so a stale environment fixes
    itself. What [deps.uv] cannot see is a dirty one: its freshness check hashes uv.lock
    and pyproject.toml, so a venv someone ran `uv pip install` into still reads as
    fresh.
    """
    shutil.rmtree(root / ".venv", ignore_errors=True)
    _check(["mise", "deps", "install", "uv", "--force"], root, run)


def _check(command: Sequence[str], root: Path, run: Run) -> None:
    status = run(command, root)
    if status != 0:
        raise EnvironmentCommandError(command, status)
