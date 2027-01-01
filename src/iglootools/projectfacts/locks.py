"""
Regenerate a project's lock files, from mise.lock to build-constraints.txt.

Each lock is regenerated in place, by its own tool, with the guards the shared Renovate
lock regenerator applies on CI, so a lock made on a laptop is the one CI would make:

- `mise lock` runs without MISE_PYTHON_VERSION, which it honours, so an interpreter
  chosen through the environment is not locked in place of the committed pin
  (mise.md › Check `mise.lock` in a scratch copy).
- uv and pnpm run by the path `mise which` gives, not through `mise exec`, which would
  start the project's `[deps]` auto-sync and install what locking does not need.
- uv locks on mise's Python, never one it downloads (python-tooling.md).
- pnpm writes only its lock (`--lockfile-only`), installing nothing.

build-constraints.txt is the hashed form of `[tool.uv] build-constraint-dependencies`,
which `uv build --require-hashes` checks the published build's backend against
(python-tooling.md › Check the published build's backend against hashes). uv.lock holds
no hashes for build dependencies, and the setting takes none.
"""

import subprocess
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

BUILD_CONSTRAINTS = "build-constraints.txt"
"""The build constraints with their hashes, which `uv build` checks against."""
DEPENDENCY_LOCKS = ".mise/locks"
"""Where mise locks an npm tool's dependency tree, which mise.lock pins by digest."""


class Lock(StrEnum):
    """A lock file a project can have, by the tool that writes it."""

    MISE = auto()
    UV = auto()
    BUILD = auto()
    PNPM = auto()


@dataclass(frozen=True)
class LockFiles:
    """What a lock is made from, and the files that regenerating it may change."""

    manifest: str
    written: tuple[str, ...]


FILES = {
    Lock.MISE: LockFiles("mise.toml", ("mise.lock", DEPENDENCY_LOCKS)),
    Lock.UV: LockFiles("pyproject.toml", ("uv.lock",)),
    Lock.BUILD: LockFiles("pyproject.toml", (BUILD_CONSTRAINTS,)),
    Lock.PNPM: LockFiles("package.json", ("pnpm-lock.yaml",)),
}


TOOLS = {Lock.MISE: "mise", Lock.UV: "uv", Lock.BUILD: "uv", Lock.PNPM: "pnpm"}
"""The tool that writes each lock."""


def lock_command(lock: Lock, tool: str, extra: Sequence[str] = ()) -> list[str]:
    """
    Return the command regenerating *lock* with the *tool* binary, plus *extra*.

    The build lock's command reads the constraints on its standard input, as
    build_requirements() gives them, and writes them with their hashes, for every
    platform (`--universal`), with nothing that would differ between runs.
    """
    match lock:
        case Lock.MISE | Lock.UV:
            return [tool, "lock", *extra]
        case Lock.BUILD:
            return build_lock_command(tool, BUILD_CONSTRAINTS, extra)
        case Lock.PNPM:
            return [tool, "install", "--lockfile-only", *extra]


def build_lock_command(tool: str, output: str, extra: Sequence[str] = ()) -> list[str]:
    """Return the uv command writing the build lock to *output*, plus *extra*."""
    return [
        tool,
        "pip",
        "compile",
        "-",
        "--universal",
        "--generate-hashes",
        "--no-header",
        "--no-annotate",
        "--quiet",
        "--output-file",
        output,
        *extra,
    ]


class NoBuildConstraintsError(ValueError):
    """pyproject.toml pins no build dependency, so there is no build lock to make."""

    def __init__(self) -> None:
        """Say what is missing."""
        super().__init__("[tool.uv] build-constraint-dependencies is empty or missing")


def build_requirements(pyproject: str) -> str:
    """
    Return `[tool.uv] build-constraint-dependencies` from *pyproject*, one per line.

    Raises NoBuildConstraintsError when it pins nothing.
    """
    uv = tomllib.loads(pyproject).get("tool", {}).get("uv", {})
    pins = uv.get("build-constraint-dependencies", [])
    if not pins:
        raise NoBuildConstraintsError
    return "".join(f"{pin}\n" for pin in pins)


def lock_environment(
    lock: Lock,
    environ: Mapping[str, str],
    python: str | None = None,
) -> dict[str, str]:
    """
    Return the environment to regenerate *lock* in, from *environ*.

    *python* is mise's interpreter, which uv locks on when *environ* names none, as it
    does outside a mise task.
    """
    env = dict(environ)
    match lock:
        case Lock.MISE:
            env.pop("MISE_PYTHON_VERSION", None)
        case Lock.UV | Lock.BUILD:
            if python is not None:
                env.setdefault("UV_PYTHON", python)
            env["UV_PYTHON_DOWNLOADS"] = "never"
        case Lock.PNPM:
            pass  # pnpm takes nothing from the environment that changes its lock
    return env


_STATUS_COLUMNS = len("XY ")
"""What precedes the path on a `git status --porcelain` line."""


def changed_files(porcelain: str) -> list[str]:
    """Return the paths `git status --porcelain` lists, untracked ones included."""
    return [
        line[_STATUS_COLUMNS:].strip()
        for line in porcelain.splitlines()
        if len(line) > _STATUS_COLUMNS
    ]


def run_in(
    command: Sequence[str],
    directory: Path,
    env: Mapping[str, str],
    stdin: str | None = None,
) -> int:
    """
    Run *command* in *directory*, output to the terminal; return its exit status.

    *stdin*, when given, is the command's standard input.
    """
    return subprocess.run(
        command,
        cwd=directory,
        env=env,
        input=stdin,
        text=True,
        check=False,
    ).returncode


def locks_iglootools(root: Path) -> bool:
    """Tell whether the project at *root* locks the iglootools command, common's too."""
    uv_lock = root / "uv.lock"
    return uv_lock.is_file() and any(
        line == 'name = "iglootools"'
        for line in uv_lock.read_text(encoding="utf-8").splitlines()
    )
