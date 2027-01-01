"""
Publishing the demo that CI recorded to asciinema.org.

GitHub-hosted runners have no route to asciinema.org, so the demo workflow records the
cast and keeps it as an artifact. These are the steps left for a developer's machine:
download the artifact, upload the cast unchanged (its title was written into the header
at record time), and point the README's asciicast embed at the new recording.
"""

import json
import re
import subprocess
from collections.abc import Callable, Sequence
from enum import StrEnum, auto
from pathlib import Path

from iglootools.projectfacts.metadata import DemoSettings

type Capture = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
"""Runs a command and returns its result with stdout and stderr captured."""

# [![asciicast](<url>.svg)](<url>), the embed near the top of the README.
_EMBED = re.compile(r"\[!\[asciicast\]\([^)]*\)\]\((?P<url>[^)]*)\)")
# asciinema prints the recording URL on success. The server need not be asciinema.org.
_RECORDING_URL = re.compile(r"https?://\S+?/a/[A-Za-z0-9]+")


class DemoErrorKind(StrEnum):
    """What went wrong while fetching or publishing the demo."""

    TOOL_MISSING = auto()
    COMMAND_FAILED = auto()
    NO_CAST_IN_ARTIFACT = auto()
    UPLOAD_FAILED = auto()
    NO_RECORDING_URL = auto()
    NO_RELEASE = auto()
    NO_EMBED = auto()
    SERVER_UNREACHABLE = auto()
    RUN_NOT_NAMED = auto()
    RUN_FAILED = auto()
    RUN_TIMED_OUT = auto()
    OTHER_RECORDING = auto()


class DemoError(RuntimeError):
    """
    A step of publishing the demo failed: its kind, the command, and what it printed.

    *stderr* is the failed command's standard error (COMMAND_FAILED, UPLOAD_FAILED),
    what asciinema printed instead of an address (NO_RECORDING_URL), or why the player's
    server gave no answer (SERVER_UNREACHABLE). *run_id* is the workflow run whose
    artifact held no cast (NO_CAST_IN_ARTIFACT) or another release's (OTHER_RECORDING),
    or that did not succeed (RUN_FAILED, RUN_TIMED_OUT). *title* is the other
    recording's title (OTHER_RECORDING).
    """

    def __init__(
        self,
        kind: DemoErrorKind,
        command: Sequence[str] = (),
        stderr: str = "",
        *,
        run_id: str = "",
        title: str = "",
    ) -> None:
        """Build the error from its kind and the fields that kind uses."""
        super().__init__(f"{kind}: {' '.join(command)} {stderr} {run_id}".rstrip())
        self.kind = kind
        self.command = tuple(command)
        self.stderr = stderr
        self.run_id = run_id
        self.title = title


def _stdout(command: Sequence[str], run: Capture) -> str:
    result = run(command)
    if result.returncode != 0:
        raise DemoError(DemoErrorKind.COMMAND_FAILED, command, result.stderr)
    return result.stdout


def download_cast(
    settings: DemoSettings,
    run_id: str,
    destination: Path,
    *,
    run: Capture,
) -> Path:
    """
    Download run *run_id*'s demo artifact into *destination*; return the cast's path.

    Raises DemoError(NO_CAST_IN_ARTIFACT) when the artifact holds no cast.
    """
    _stdout(
        [
            "gh", "run", "download", run_id,
            "--name", settings.artifact, "--dir", str(destination),
        ],
        run,
    )  # fmt: skip
    casts = sorted(destination.rglob(settings.cast))
    if not casts:
        raise DemoError(DemoErrorKind.NO_CAST_IN_ARTIFACT, run_id=run_id)
    return casts[0]


def cast_title(cast: Path) -> str | None:
    """Return the title in the cast's JSON header, or None when it has none."""
    with cast.open(encoding="utf-8") as handle:
        return parse_title(handle.readline())


def parse_title(header: str) -> str | None:
    """Return the title in a cast's first line, or None when it has none."""
    try:
        parsed = json.loads(header)
    except json.JSONDecodeError:
        return None
    match parsed:
        case {"title": str(title)} if title:
            return title
        case _:
            return None


def upload(cast: Path, *, run: Capture) -> str:
    """Upload *cast*; returns everything asciinema printed, which holds the URL."""
    command = ["asciinema", "upload", str(cast)]
    result = run(command)
    if result.returncode != 0:
        raise DemoError(DemoErrorKind.UPLOAD_FAILED, command, result.stderr)
    return f"{result.stdout}{result.stderr}"


def recording_url(upload_output: str) -> str | None:
    """Return the recording URL asciinema printed on upload, or None if it has none."""
    match = _RECORDING_URL.search(upload_output)
    return match.group(0).rstrip(".,") if match else None


def render_embed(url: str) -> str:
    """Return the README's asciicast embed, a linked image, for the recording *url*."""
    return f"[![asciicast]({url}.svg)]({url})"


def embedded_url(readme: str) -> str | None:
    """Return the address the README's asciicast embed links to, None without one."""
    found = _EMBED.search(readme)
    return str(found["url"]) if found else None


def apply_embed(readme: str, url: str) -> str | None:
    """Return the README with its first embed pointed at *url*, None without one."""
    updated, count = _EMBED.subn(lambda _: render_embed(url), readme, count=1)
    return updated if count == 1 else None
