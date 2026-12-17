"""
Every program and credential an iglootools command depends on, declared once.

Each subsystem checks its own subset before its first change, so a missing tool fails a
command cleanly, with how to fix it, instead of half way: a release whose version bump
has merged but whose tags could not be made. `iglootools preflight` checks them all.
"""

import json
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast

type Which = Callable[[str], str | None]
"""Finds a program on PATH, as shutil.which does."""

type Run = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]

TOKEN_VARIABLES = ("GH_TOKEN", "GITHUB_TOKEN")


class Kind(StrEnum):
    """How a requirement is checked: a program on PATH, or a GitHub token."""

    PROGRAM = "program"
    GITHUB_TOKEN = "github-token"  # noqa: S105 - a requirement kind, not a secret
    MISE_TOOLS = "mise-tools"
    DEPENDENCIES = "dependencies"


@dataclass(frozen=True)
class Requirement:
    """A program or credential a command needs: what it is for and how to get it."""

    name: str
    purpose: str
    fix: str
    kind: Kind = Kind.PROGRAM


GIT = Requirement(
    "git",
    "creates branches, commits and pushes",
    "install git: https://git-scm.com/downloads",
)
MISE = Requirement(
    "mise",
    "runs the project's tasks, and uv to regenerate uv.lock",
    "install mise: https://mise.jdx.dev/installing-mise.html",
)
CLAUDE = Requirement(
    "claude",
    "validates and tags a release of the plugin, and updates it after an adopt",
    "install Claude Code: https://docs.claude.com/en/docs/claude-code/setup",
)
GITHUB_TOKEN = Requirement(
    "GitHub token",
    "calls GitHub's API as you",
    "set GH_TOKEN, or install gh and run `gh auth login`",
    Kind.GITHUB_TOKEN,
)

MISE_TOOLS = Requirement(
    "mise tools",
    "the tools the project's mise.toml pins, which its tasks run",
    "run `mise install`",
    Kind.MISE_TOOLS,
)
DEPENDENCIES = Requirement(
    "dependencies",
    "the project's environment, installed from its lock files by mise deps",
    "run `mise deps install`",
    Kind.DEPENDENCIES,
)

DOCKER = Requirement(
    "docker",
    "runs the containers the test suites that name it need",
    "install Docker and start it: https://docs.docker.com/get-started/get-docker/",
)

GITHUB = (GIT, GITHUB_TOKEN)
"""What every command that calls GitHub needs."""
COMMON = (GIT, GITHUB_TOKEN, MISE, CLAUDE)
"""What adopting or releasing iglootools/common needs."""
BUILD = (MISE,)
"""What `iglootools repo run` needs."""
TASKS = (GIT, MISE, MISE_TOOLS, DEPENDENCIES)
"""What a project's mise tasks need: `iglootools preflight --tasks` checks it."""
WORKSPACE_MISE = (*GITHUB, MISE)
"""
What `iglootools workspace sync` and `run` need.

Both run mise: sync to install the workspace's own iglootools, run to run each task.
"""

SUBSYSTEMS = {
    "repo": GITHUB,
    "github-workflows link-report": GITHUB,
    "common": COMMON,
    "repo adopt-common": COMMON,
    "workspace": GITHUB,
    "workspace sync": WORKSPACE_MISE,
    "workspace run": WORKSPACE_MISE,
    "workspace adopt-common": COMMON,
    "repo run": BUILD,
    "preflight --tasks": TASKS,
}
ALL = tuple(
    dict.fromkeys(
        requirement for group in SUBSYSTEMS.values() for requirement in group
    ),
)


def needed_by(requirement: Requirement) -> list[str]:
    """List the subsystems whose commands need *requirement*."""
    return [name for name, group in SUBSYSTEMS.items() if requirement in group]


class Status(StrEnum):
    """What checking a requirement found: how it is met, or why it is missing."""

    FOUND = "found"
    NOT_ON_PATH = "not-on-path"
    MISE_NOT_ON_PATH = "mise-not-on-path"
    COMMAND_FAILED = "command-failed"
    TOOLS_INSTALLED = "tools-installed"
    TOOLS_MISSING = "tools-missing"
    DEPENDENCIES_UP_TO_DATE = "dependencies-up-to-date"
    DEPENDENCIES_STALE = "dependencies-stale"
    TOKEN_FROM_VARIABLE = "token-from-variable"  # noqa: S105 - a status, not a secret
    TOKEN_FROM_GH = "token-from-gh"  # noqa: S105 - a status, not a secret
    NO_TOKEN_NOR_GH = "no-token-nor-gh"  # noqa: S105 - a status, not a secret
    GH_NOT_LOGGED_IN = "gh-not-logged-in"


MET = frozenset(
    {
        Status.FOUND,
        Status.TOOLS_INSTALLED,
        Status.DEPENDENCIES_UP_TO_DATE,
        Status.TOKEN_FROM_VARIABLE,
        Status.TOKEN_FROM_GH,
    },
)
"""The statuses of a requirement that is met."""


@dataclass(frozen=True)
class Result:
    """
    Whether a requirement is met: its status, with the fields that status uses.

    *path* is where a program was found (FOUND); *items* the tools missing
    (TOOLS_MISSING) or the dependencies stale (DEPENDENCIES_STALE); *output* the last
    line a failed command printed (COMMAND_FAILED); *variable* the environment variable
    the token came from (TOKEN_FROM_VARIABLE).
    """

    requirement: Requirement
    status: Status
    path: str = ""
    items: tuple[str, ...] = ()
    output: str = ""
    variable: str = ""

    @property
    def ok(self) -> bool:
        """Tell whether the requirement is met."""
        return self.status in MET


def capture(
    command: Sequence[str],
    directory: Path,
) -> subprocess.CompletedProcess[str]:
    """Run *command* in *directory*, capturing its text output, whatever its status."""
    return subprocess.run(
        command,
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
    )


def check(
    requirements: Sequence[Requirement],
    root: Path,
    *,
    environ: Mapping[str, str],
    which: Which = shutil.which,
    run: Run = capture,
) -> list[Result]:
    """Whether each of *requirements* is met, and where it was found."""
    return [
        _check(requirement, root, environ, which, run) for requirement in requirements
    ]


def _check(
    requirement: Requirement,
    root: Path,
    environ: Mapping[str, str],
    which: Which,
    run: Run,
) -> Result:
    match requirement.kind:
        case Kind.PROGRAM:
            found = which(requirement.name)
            return (
                Result(requirement, Status.NOT_ON_PATH)
                if found is None
                else Result(requirement, Status.FOUND, path=found)
            )
        case Kind.GITHUB_TOKEN:
            return _token(requirement, root, environ, which, run)
        case Kind.MISE_TOOLS:
            return _mise_tools(requirement, root, which, run)
        case Kind.DEPENDENCIES:
            return _dependencies(requirement, root, which, run)


def _mise_tools(
    requirement: Requirement,
    root: Path,
    which: Which,
    run: Run,
) -> Result:
    """Whether every tool the config files at *root* pin is installed."""
    if which("mise") is None:
        return Result(requirement, Status.MISE_NOT_ON_PATH)
    result = run(["mise", "ls", "--current", "--json"], root)
    if result.returncode != 0:
        return Result(requirement, Status.COMMAND_FAILED, output=_last_line(result))
    listed = cast(
        "dict[str, list[dict[str, object]]]",
        json.loads(result.stdout or "{}"),
    )
    missing = sorted(
        f"{tool}@{version.get('version')}"
        for tool, versions in listed.items()
        for version in versions
        if not version.get("installed")
    )
    return (
        Result(requirement, Status.TOOLS_MISSING, items=tuple(missing))
        if missing
        else Result(requirement, Status.TOOLS_INSTALLED)
    )


def _dependencies(
    requirement: Requirement,
    root: Path,
    which: Which,
    run: Run,
) -> Result:
    """Whether `mise deps install` would install nothing at *root*."""
    if which("mise") is None:
        return Result(requirement, Status.MISE_NOT_ON_PATH)
    result = run(["mise", "deps", "install", "--dry-run"], root)
    if result.returncode != 0:
        return Result(requirement, Status.COMMAND_FAILED, output=_last_line(result))
    stale = [
        line.split("Would install:", 1)[1].strip()
        for line in (result.stdout + result.stderr).splitlines()
        if "Would install:" in line
    ]
    return (
        Result(requirement, Status.DEPENDENCIES_STALE, items=tuple(stale))
        if stale
        else Result(requirement, Status.DEPENDENCIES_UP_TO_DATE)
    )


def _last_line(result: subprocess.CompletedProcess[str]) -> str:
    lines = (result.stderr or result.stdout).strip().splitlines()
    return lines[-1] if lines else f"exited {result.returncode}"


def _token(
    requirement: Requirement,
    root: Path,
    environ: Mapping[str, str],
    which: Which,
    run: Run,
) -> Result:
    for variable in TOKEN_VARIABLES:
        if environ.get(variable, ""):
            return Result(
                requirement,
                Status.TOKEN_FROM_VARIABLE,
                variable=variable,
            )
    if which("gh") is None:
        return Result(requirement, Status.NO_TOKEN_NOR_GH)
    result = run(["gh", "auth", "token"], root)
    if result.returncode != 0 or not result.stdout.strip():
        return Result(requirement, Status.GH_NOT_LOGGED_IN)
    return Result(requirement, Status.TOKEN_FROM_GH)
