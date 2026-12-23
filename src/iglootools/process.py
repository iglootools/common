"""Run a command and capture its output, with git's and ssh's prompts off."""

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
