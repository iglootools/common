"""
What the workspace inherits from common's newest release: its version and its tools.

The workspace's `mise.toml` is not a template: it holds the entries of common's own
`mise.toml` at the release that INHERITED names, with their values, so a guideline
change reaches the workspace through common's file, which follows the guidelines. mise
applies the workspace's `mise.toml` in every project below it too, so INHERITED names
only what each project sets the same way: the tools, the uv variables, sourcing the uv
environment and installing it, both of which mise does for the nearest uv project.
"""

import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from typing import cast

from iglootools.commonpins import commonreleases
from iglootools.foundation.versions import Version
from iglootools.services.github import contents
from iglootools.services.github.client import GitHub

MISE_CONFIG = "mise.toml"
PYPROJECT = "pyproject.toml"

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
    version = commonreleases.latest_release(github)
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
    text = contents.read_text(github, commonreleases.COMMON, path, ref=tag)
    if text is None:
        raise ToolchainError(ToolchainErrorKind.NO_FILE, tag, [path])
    return tomllib.loads(text)
