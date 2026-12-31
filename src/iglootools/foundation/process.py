"""
Run a command: its output captured or logged, in this process's environment or another.

What runs a project's own tools drops this process's virtual environment and mise state
first (child_environment), or common's Python and tools would come before the project's.
"""

import os
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

type Run = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]

NONINTERACTIVE = {
    "GIT_TERMINAL_PROMPT": "0",
    "SSH_ASKPASS_REQUIRE": "never",
    "GCM_INTERACTIVE": "never",
}
"""Make git and ssh fail rather than prompt: several projects run at once, and a prompt
for one key's passphrase would wait on a terminal nobody is watching."""


def noninteractive(environ: Mapping[str, str]) -> dict[str, str]:
    """*environ* with git's and ssh's prompts turned into failures."""
    ssh = environ.get("GIT_SSH_COMMAND", "ssh")
    batch = ssh if "BatchMode" in ssh else f"{ssh} -o BatchMode=yes"
    return {**environ, **NONINTERACTIVE, "GIT_SSH_COMMAND": batch}


def capture(
    command: Sequence[str],
    directory: Path,
) -> subprocess.CompletedProcess[str]:
    """Run *command* in *directory*, capturing its text output, prompts turned off."""
    return subprocess.run(
        command,
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
        env=noninteractive(os.environ),
    )


type RunLogged = Callable[[Sequence[str], Path, Path], int]
"""Runs a command in a directory, its output to a log file; returns its status."""


def child_environment(environ: Mapping[str, str]) -> dict[str, str]:
    """
    Return *environ* without the virtual environment and mise state of this process.

    Drops VIRTUAL_ENV and its `bin` from PATH, uv's recursion counter, and mise's
    record of the shell's activation (`__MISE_*`), so mise builds each project's
    environment from its own configuration.
    """
    venv = environ.get("VIRTUAL_ENV", "")
    path = os.pathsep.join(
        entry
        for entry in environ.get("PATH", "").split(os.pathsep)
        if not (venv and Path(entry) == Path(venv) / "bin")
    )
    return {
        **{
            key: value
            for key, value in environ.items()
            if key not in {"VIRTUAL_ENV", "UV_RUN_RECURSION_DEPTH"}
            and not key.startswith("__MISE_")
        },
        "PATH": path,
    }


def captured(environ: Mapping[str, str]) -> Run:
    """Return a runner that captures a command's output, in *environ*."""

    def run(
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            cwd=directory,
            capture_output=True,
            text=True,
            env=dict(environ),
            check=False,
        )

    return run


def logged(environ: Mapping[str, str]) -> RunLogged:
    """Return a runner that sends a command's output to a log, in *environ*."""

    def run(command: Sequence[str], directory: Path, log: Path) -> int:
        with log.open("w", encoding="utf-8") as handle:
            return subprocess.run(
                command,
                cwd=directory,
                stdout=handle,
                stderr=subprocess.STDOUT,
                env=dict(environ),
                check=False,
            ).returncode

    return run
