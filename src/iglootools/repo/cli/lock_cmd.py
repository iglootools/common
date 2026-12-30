"""The hidden `iglootools repo lock-*` commands, which the lock tasks run."""

import os
import tempfile
from pathlib import Path

import typer

from iglootools.build import cliwiring as build_wiring, locks
from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.invocation import invocation
from iglootools.git import local
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.process import capture
from iglootools.repo.cli.app import app


def _regenerate(ctx: typer.Context, lock: locks.Lock) -> None:
    """Regenerate *lock* at --root, then say which of its files changed."""
    ensure(ctx, (requirements.GIT, requirements.MISE))
    root = invocation(ctx).root
    files = locks.FILES[lock]
    if not (root / files.manifest).is_file():
        warn(f"No {files.manifest} at {root}, so no {lock} lock to regenerate.")
        raise typer.Exit(2)
    tool = "mise" if lock == locks.Lock.MISE else _mise_tool(root, locks.TOOLS[lock])
    python = (
        _mise_which(root, "python")
        if lock in (locks.Lock.UV, locks.Lock.BUILD)
        else None
    )
    command = locks.lock_command(lock, tool, ctx.args)
    status = locks.run_in(
        command,
        root,
        locks.lock_environment(lock, os.environ, python),
        _build_requirements_or_exit(root) if lock == locks.Lock.BUILD else None,
    )
    if status != 0:
        warn(f"{' '.join(command)} exited {status}.")
        raise typer.Exit(1)
    changed = locks.changed_files(
        local.git(root, "status", "--porcelain", "--", *files.written),
    )
    if not changed:
        say(marked(Mark.OK, f"{files.written[0]} was already up to date."))
        return
    say(marked(Mark.OK, f"Regenerated: {', '.join(changed)}. Stage and commit them."))


def _mise_which(root: Path, tool: str) -> str | None:
    """Return the path of mise's *tool* for *root*, None when it has none installed."""
    found = capture(["mise", "which", tool], root)
    path = found.stdout.strip()
    return path if found.returncode == 0 and path else None


def _mise_tool(root: Path, tool: str) -> str:
    """Return the path of mise's *tool* for *root*, or exit 1 saying to install it."""
    path = _mise_which(root, tool)
    if path is None:
        warn(f"mise has no {tool} installed for {root}: run `mise install` first.")
        raise typer.Exit(1)
    return path


@app.command("lock-mise", hidden=True, context_settings=build_wiring.EXTRA_ARGS)
def lock_mise_cmd(ctx: typer.Context) -> None:
    """
    Regenerate mise.lock from mise.toml, as the shared lock regenerator does on CI.

    Runs `mise lock` in place, without MISE_PYTHON_VERSION, which mise would lock
    instead of the pinned Python, and lists what changed: mise.lock, and the dependency
    locks of npm tools under .mise/locks/, which must be committed with it. Arguments
    after the command go to `mise lock`.
    """
    _regenerate(ctx, locks.Lock.MISE)


@app.command("lock-uv", hidden=True, context_settings=build_wiring.EXTRA_ARGS)
def lock_uv_cmd(ctx: typer.Context) -> None:
    """
    Regenerate uv.lock from pyproject.toml, on mise's Python.

    Runs mise's uv by its path, so mise's `deps` auto-sync installs nothing, with
    UV_PYTHON set to mise's Python unless the environment sets it, and downloads
    turned off. Arguments after the command go to `uv lock`, such as
    `--upgrade-package <name>`.
    """
    _regenerate(ctx, locks.Lock.UV)


@app.command("lock-build", hidden=True, context_settings=build_wiring.EXTRA_ARGS)
def lock_build_cmd(ctx: typer.Context) -> None:
    """
    Regenerate build-constraints.txt from build-constraint-dependencies, with hashes.

    Runs mise's uv by its path, as lock-uv does, compiling the pins in pyproject.toml's
    `tool.uv.build-constraint-dependencies` with the hash of every file each one
    publishes, which `iglootools python build` then requires. Arguments after the
    command go to `uv pip compile`.
    """
    _regenerate(ctx, locks.Lock.BUILD)


@app.command("lock-build-check", hidden=True)
def lock_build_check_cmd(ctx: typer.Context) -> None:
    """
    Fail when build-constraints.txt differs from what lock-build would write.

    Compiles the pins into a scratch file and compares it with the committed one, so
    the check never writes to the project.
    """
    ensure(ctx, (requirements.GIT, requirements.MISE))
    root = invocation(ctx).root
    committed = root / locks.BUILD_CONSTRAINTS
    if not committed.is_file():
        warn(
            f"No {locks.BUILD_CONSTRAINTS} at {root}:"
            " run `iglootools repo lock build`.",
        )
        raise typer.Exit(1)
    tool = _mise_tool(root, "uv")
    env = locks.lock_environment(
        locks.Lock.BUILD,
        os.environ,
        _mise_which(root, "python"),
    )
    with tempfile.TemporaryDirectory() as scratch:
        fresh = Path(scratch) / locks.BUILD_CONSTRAINTS
        status = locks.run_in(
            locks.build_lock_command(tool, str(fresh)),
            root,
            env,
            _build_requirements_or_exit(root),
        )
        if status != 0:
            warn(f"uv pip compile exited {status}.")
            raise typer.Exit(1)
        if fresh.read_text(encoding="utf-8") != committed.read_text(encoding="utf-8"):
            warn(
                f"{locks.BUILD_CONSTRAINTS} is out of date with"
                " build-constraint-dependencies: run `iglootools repo lock build`.",
            )
            raise typer.Exit(1)
    say(marked(Mark.OK, f"{locks.BUILD_CONSTRAINTS} is up to date."))


def _build_requirements_or_exit(root: Path) -> str:
    """Return the build constraints pyproject.toml pins, or exit 2 when it pins none."""
    try:
        return locks.build_requirements(
            (root / "pyproject.toml").read_text(encoding="utf-8"),
        )
    except locks.NoBuildConstraintsError:
        warn("pyproject.toml has no [tool.uv] build-constraint-dependencies to lock.")
        raise typer.Exit(2) from None


@app.command("lock-pnpm", hidden=True, context_settings=build_wiring.EXTRA_ARGS)
def lock_pnpm_cmd(ctx: typer.Context) -> None:
    """
    Regenerate pnpm-lock.yaml from package.json, installing nothing.

    Runs mise's pnpm by its path with `install --lockfile-only`, which writes the lock
    alone and leaves node_modules as it is. Arguments after the command go to pnpm.
    """
    _regenerate(ctx, locks.Lock.PNPM)
