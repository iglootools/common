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

The `mise.toml` is not a template: it holds the entries of common's own `mise.toml` at
the release that INHERITED names, with their values, so a guideline change reaches the
workspace through common's file, which follows the guidelines. mise applies the
workspace's `mise.toml` in every project below it too, so INHERITED names only what
each project sets the same way: the tools, the uv variables, sourcing the uv
environment and installing it, both of which mise does for the nearest uv project.
"""

import json
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path
from textwrap import dedent
from typing import cast

from iglootools import pins
from iglootools.claude.plugin import MARKETPLACE, PLUGIN, PROJECT_PLUGINS, SETTINGS
from iglootools.github import contents
from iglootools.github.client import GitHub, GitHubError
from iglootools.process import Run
from iglootools.versions import Version

MISE_CONFIG = "mise.toml"
PYPROJECT = "pyproject.toml"
CLAUDE_SETTINGS = str(SETTINGS)
INSTALLED_FROM = (MISE_CONFIG, PYPROJECT)
"""The files `uv sync` installs from: a change to one installs again."""
HEADER = (
    "# Written by `iglootools workspace sync` for the newest release of\n"
    "# iglootools/common, and rewritten for the next: edits here are lost.\n"
)

type KeyPath = tuple[str, ...]
"""A key in a TOML document, table by table: ("settings", "python", "uv_venv_auto")."""

INHERITED: tuple[KeyPath, ...] = (
    ("tools", "python"),
    ("tools", "uv"),
    ("env", "UV_PYTHON"),
    ("env", "UV_PYTHON_DOWNLOADS"),
    ("env", "UV_PYTHON_PREFERENCE"),
    ("settings", "experimental"),
    ("settings", "python", "uv_venv_auto"),
    ("deps", "uv", "auto"),
)
"""
The entries the workspace's `mise.toml` takes from common's, at the release.

Only what every project sets the same way: mise applies the workspace's file in each
project below it, where anything else would override the project's own.
"""

PYTHON: KeyPath = ("tools", "python")
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


class ToolchainErrorKind(StrEnum):
    """Why common's newest release gives no toolchain."""

    NO_RELEASE = auto()
    NO_FILE = auto()
    MISSING_PIN = auto()


class ToolchainError(ValueError):
    """
    Common's newest release could not be read: there is none, or it lacks a pin.

    *tag* is the release read, *missing* the files or pins it lacks.
    """

    def __init__(
        self,
        kind: ToolchainErrorKind,
        tag: str = "",
        missing: Sequence[str] = (),
    ) -> None:
        """Build the error from its kind, the release and what it lacks."""
        super().__init__(f"{kind}: {tag} {', '.join(missing)}".strip())
        self.kind = kind
        self.tag = tag
        self.missing = tuple(missing)


class UnrenderableValueError(TypeError):
    """A value of common's `mise.toml` the workspace file cannot write as TOML."""

    def __init__(self, value: object) -> None:
        """Build the error from the value."""
        super().__init__(f"no TOML form for {type(value).__name__} {value!r}")
        self.value = value


@dataclass(frozen=True)
class Toolchain:
    """
    Common's newest release, and what the workspace's files take from it.

    The Python range common supports, and each `mise.toml` entry INHERITED names, with
    its value.
    """

    version: Version
    requires_python: str
    mise: tuple[tuple[KeyPath, object], ...]

    @property
    def python(self) -> str:
        """Return the Python version common pins."""
        return str(dict(self.mise)[PYTHON])


def recommended(github: GitHub) -> Toolchain:
    """
    Read common's newest release, and the entries the workspace takes from it.

    Raises ToolchainError when there is no release, or it lacks a file or an entry;
    GitHubError when GitHub cannot be asked.
    """
    version = pins.latest_release(github)
    if version is None:
        raise ToolchainError(ToolchainErrorKind.NO_RELEASE)
    return at_release(github, version)


def at_release(github: GitHub, version: Version) -> Toolchain:
    """
    Read common's release *version*, and the entries the workspace takes from it.

    Raises ToolchainError when it lacks a file or an entry; GitHubError when GitHub
    cannot be asked, or has no such release.
    """
    tag = version.tag
    mise = _read_toml(github, tag, MISE_CONFIG)
    requires = lookup(
        _read_toml(github, tag, PYPROJECT),
        ("project", "requires-python"),
    )
    entries, missing = select(mise, INHERITED)
    absent = [
        *(f"{MISE_CONFIG} {describe_key(path)}" for path in missing),
        *([] if isinstance(requires, str) else [f"{PYPROJECT} requires-python"]),
    ]
    if absent:
        raise ToolchainError(ToolchainErrorKind.MISSING_PIN, tag, absent)
    return Toolchain(version, str(requires), entries)


def select(
    document: Mapping[str, object],
    paths: Sequence[KeyPath],
) -> tuple[tuple[tuple[KeyPath, object], ...], list[KeyPath]]:
    """Return each of *paths* found in *document* with its value, and those missing."""
    found = [(path, lookup(document, path)) for path in paths]
    return (
        tuple((path, value) for path, value in found if value is not None),
        [path for path, value in found if value is None],
    )


def lookup(document: object, path: KeyPath) -> object | None:
    """Return the value at *path* in *document*; None if a table on the way lacks it."""
    if not path:
        return document
    if not isinstance(document, dict):
        return None
    return lookup(cast("dict[str, object]", document).get(path[0]), path[1:])


def describe_key(path: KeyPath) -> str:
    """Return *path* as written in the file: `[settings] python.uv_venv_auto`."""
    return f"[{path[0]}] {'.'.join(path[1:])}"


def _read_toml(github: GitHub, tag: str, path: str) -> Mapping[str, object]:
    """Return the TOML file *path* of common at *tag*; raise when there is none."""
    text = contents.read_text(github, pins.COMMON, path, ref=tag)
    if text is None:
        raise ToolchainError(ToolchainErrorKind.NO_FILE, tag, [path])
    return tomllib.loads(text)


def render_mise_config(toolchain: Toolchain) -> str:
    """
    Return the workspace's `mise.toml`: each inherited entry under its table.

    A key below the table is written dotted (`python.uv_venv_auto = "source"`), which
    TOML reads as the nested table common's file declares.
    """
    tables = dict.fromkeys(path[0] for path, _ in toolchain.mise)
    sections = [
        "\n".join(
            [
                f"[{table}]",
                *(
                    f"{'.'.join(map(_key, path[1:]))} = {_value(value)}"
                    for path, value in toolchain.mise
                    if path[0] == table
                ),
            ],
        )
        for table in tables
    ]
    return (
        HEADER
        + "# Taken from common's mise.toml. mise applies this file in every project\n"
        + "# below it as well, so it holds only what each project sets alike.\n\n"
        + "\n\n".join(sections)
        + "\n"
    )


def _key(key: str) -> str:
    return key if _BARE_KEY.fullmatch(key) else json.dumps(key)


def _value(value: object) -> str:
    """Return *value* as TOML: a string, boolean, number, list or inline table."""
    match value:
        case bool():
            return "true" if value else "false"
        case str():
            return json.dumps(value)
        case int() | float():
            return str(value)
        case list():
            return (
                "["
                + ", ".join(_value(item) for item in cast("list[object]", value))
                + "]"
            )
        case dict():
            pairs = cast("dict[str, object]", value).items()
            return "{ " + ", ".join(f"{_key(k)} = {_value(v)}" for k, v in pairs) + " }"
        case _:
            raise UnrenderableValueError(value)


def render_pyproject(toolchain: Toolchain) -> str:
    """Return the workspace's `pyproject.toml` for *toolchain*."""
    return HEADER + dedent(f"""\
        # The iglootools command, for running it in the workspace.

        [project]
        name = "iglootools-workspace"
        version = "0"
        requires-python = "{toolchain.requires_python}"

        [dependency-groups]
        dev = [
          "iglootools @ git+https://github.com/{pins.COMMON.slug}@{toolchain.version.tag}",
        ]

        [tool.uv]
        package = false
        """)


def render_claude_settings() -> str:
    """
    Return the workspace's `.claude/settings.json`, as each project declares it.

    The iglootools plugin with the marketplace it comes from, and PROJECT_PLUGINS,
    since the workspace has a `pyproject.toml`
    (guidelines/project-setup/claude-code.md). JSON holds no comment, so the file
    does not say that sync rewrites it.
    """
    settings = {
        "extraKnownMarketplaces": {
            MARKETPLACE: {"source": {"source": "github", "repo": pins.COMMON.slug}},
        },
        "enabledPlugins": dict.fromkeys(sorted([PLUGIN, *PROJECT_PLUGINS]), True),
    }
    return json.dumps(settings, indent=2) + "\n"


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
