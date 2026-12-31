"""
The workspace's own setup: the iglootools command at common's newest release.

The workspace is set up as a project without Python of its own is
(guidelines/project-setup/iglootools-cli.md): a `pyproject.toml` declaring the command
as a dev dependency pinned to the release, locked in `uv.lock` and installed in `.venv`,
and a `mise.toml` that makes `iglootools` work there bare, as in every project.
Workspace sync writes both files for each new release, which is what keeps them on it.
It also writes the workspace's `.claude/settings.json`, which enables the iglootools
plugin and the language server every project with Python enables, so a Claude Code
session opened in the workspace gets the guidelines.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path

from iglootools.checkouts.setupfiles import (
    render_claude_settings,
    render_mise_config,
    render_pyproject,
)
from iglootools.checkouts.toolchain import (
    MISE_CONFIG,
    PYPROJECT,
    Toolchain,
    ToolchainError,
)
from iglootools.foundation.process import Run
from iglootools.foundation.versions import Version
from iglootools.services.github.client import GitHubError
from iglootools.tools.claude.plugin import SETTINGS

CLAUDE_SETTINGS = str(SETTINGS)


INSTALLED_FROM = (MISE_CONFIG, PYPROJECT)
"""The files `uv sync` installs from: a change to one installs again."""


class SetupStepKind(StrEnum):
    """What setting the workspace up does: write a file, or install iglootools."""

    CREATE = auto()
    WRITE = auto()
    INSTALL = auto()


@dataclass(frozen=True)
class SetupStep:
    """
    One step of setting the workspace up, with the fields its kind uses.

    A CREATE makes the directory *name*; a WRITE writes *text* to the file *name*; an
    INSTALL trusts the workspace's mise.toml and installs iglootools *version* with
    uv, on Python *python*.
    """

    kind: SetupStepKind
    name: str = ""
    text: str = ""
    version: Version | None = None
    python: str = ""


@dataclass(frozen=True)
class SetupFailure:
    """A command setting the workspace up failed: *command*, and what it printed."""

    command: tuple[str, ...]
    output: str


type SetupProblem = SetupFailure | GitHubError | ToolchainError
"""What kept the workspace from being set up: a failed command, or no toolchain."""


@dataclass(frozen=True)
class SetupResult:
    """
    What setting the workspace up did, or would do; and what failed, if anything.

    *done* holds the steps carried out, or in a dry run, the steps of the plan.
    *release* is common's release the workspace was set up for, None if not read.
    """

    done: list[SetupStep] = field(default_factory=list[SetupStep])
    problems: list[SetupProblem] = field(default_factory=list[SetupProblem])
    release: Version | None = None


@dataclass(frozen=True)
class SetupState:
    """The workspace's files as they are, None if missing, and whether installed."""

    texts: dict[str, str | None]
    installed: bool


def read_setup_state(workspace: Path) -> SetupState:
    """Read the workspace's files and whether uv installed it, changing nothing."""
    return SetupState(
        texts={
            name: _read(workspace / name)
            for name in (MISE_CONFIG, PYPROJECT, CLAUDE_SETTINGS)
        },
        installed=(workspace / "uv.lock").is_file() and (workspace / ".venv").is_dir(),
    )


def plan_set_up(state: SetupState, toolchain: Toolchain) -> list[SetupStep]:
    """
    Decide which of the workspace's files to write for *toolchain*, and to install.

    Installs whenever `mise.toml` or `pyproject.toml` changes or nothing is installed
    yet, and does nothing once every file matches and the workspace is installed.
    """
    wanted = {
        MISE_CONFIG: render_mise_config(toolchain),
        PYPROJECT: render_pyproject(toolchain),
        CLAUDE_SETTINGS: render_claude_settings(),
    }
    writes = [
        SetupStep(SetupStepKind.WRITE, name=name, text=text)
        for name, text in wanted.items()
        if state.texts.get(name) != text
    ]
    reinstall = not state.installed or any(
        step.name in INSTALLED_FROM for step in writes
    )
    return [
        *writes,
        *(
            [
                SetupStep(
                    SetupStepKind.INSTALL,
                    version=toolchain.version,
                    python=toolchain.python,
                ),
            ]
            if reinstall
            else []
        ),
    ]


def set_up(workspace: Path, steps: Sequence[SetupStep], *, run: Run) -> SetupResult:
    """
    Carry out *steps* in *workspace*, in turn, and return those done and any failure.

    An install trusts the `mise.toml` written, and runs `uv sync` through mise, which
    locks and installs the command; a failed command stops it, as a problem. *run* is
    given the environment the command should see, not this process's.
    """
    for index, step in enumerate(steps):
        failure = _carry_out(workspace, step, run=run)
        if failure is not None:
            return SetupResult(list(steps[:index]), [failure])
    return SetupResult(list(steps))


def _carry_out(workspace: Path, step: SetupStep, *, run: Run) -> SetupFailure | None:
    match step.kind:
        case SetupStepKind.CREATE:
            (workspace / step.name).mkdir(exist_ok=True)
            return None
        case SetupStepKind.WRITE:
            path = workspace / step.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(step.text, encoding="utf-8")
            return None
        case SetupStepKind.INSTALL:
            return _install(workspace, step, run=run)


def _install(workspace: Path, step: SetupStep, *, run: Run) -> SetupFailure | None:
    commands = [
        ["mise", "trust", "--quiet", str(workspace / MISE_CONFIG)],
        ["mise", "exec", "--", "uv", "sync", "--python", step.python],
    ]
    for command in commands:
        result = run(command, workspace)
        if result.returncode != 0:
            return SetupFailure(
                tuple(command),
                (result.stderr or result.stdout).strip(),
            )
    return None


def _read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.is_file() else None
