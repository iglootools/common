"""
The mise tools a release renamed, and the mise version it needs.

A release that lints with a tool under a new name fails every project still pinning the
old one, so adopting moves the pin in `mise.toml`, and the tool's configuration file
with it. The version stays the project's, except for a tool whose new name starts at
another version. Renovate moves it from there, as it moves mise's own version in the
workflows, which adopting raises only when it is too old for the release
(architecture-decision-record.md, ADR-010).

A rename stays listed while a project may still pin a release from before it.
"""

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from iglootools.githubworkflows.generate import MISE_VERSION_MARKER
from iglootools.pins import Run, capture

MISE_TOML = "mise.toml"
MISE_LOCK = "mise.lock"
MINIMUM_MISE = "2026.12.11"
"""The oldest mise that knows every tool common's guidelines name (workflows.md)."""


@dataclass(frozen=True)
class ToolRename:
    """
    A tool pinned as *old* in `[tools]`, now *new*.

    *version* is the one to pin when *old*'s does not exist under the new name, and
    *config* the configuration file's old and new paths, when it has one.
    """

    old: str
    new: str
    version: str | None = None
    config: tuple[str, str] | None = None


RENAMED = (
    ToolRename(
        "jactionlint",
        "arbitre",
        version="3.1.0",
        config=(".github/jactionlint.yaml", ".github/arbitre.yaml"),
    ),
    ToolRename("github:jdx/arbitre", "arbitre"),
)

_MISE_VERSION = re.compile(
    rf"^(?P<before>[ \t]*{re.escape(MISE_VERSION_MARKER)}\n[ \t]*version:[ \t]*)"
    r"(?P<version>\d+(?:\.\d+)*)[ \t]*$",
    re.MULTILINE,
)


def rename(mise_toml: str) -> tuple[str, int]:
    """
    Return *mise_toml* with every renamed tool pinned by its new name, and how many.

    Only the name and the version are kept: an option was for the old name. A tool is
    left alone when the new name is pinned too, or its pin is not on a line of its own.
    """
    count = 0
    for renamed in RENAMED:
        moved = _renamed(mise_toml, renamed)
        if moved is not None:
            mise_toml = moved
            count += 1
    return mise_toml, count


def _renamed(text: str, renamed: ToolRename) -> str | None:
    """Return *text* with *renamed* made, None when there is nothing to do safely."""
    tools = _table(text, "tools")
    if renamed.old not in tools or renamed.new in tools:
        return None
    pin = tools[renamed.old]
    options = cast("dict[str, object]", pin) if isinstance(pin, dict) else {}
    version = renamed.version or (options.get("version") if options else pin)
    line = re.compile(
        rf"^[ \t]*(?:{re.escape(json.dumps(renamed.old))}|{re.escape(renamed.old)})"
        r"[ \t]*=.*$",
        re.MULTILINE,
    )
    moved = line.sub(lambda _: f"{renamed.new} = {json.dumps(version)}", text, count=1)
    expected = {
        **{name: value for name, value in tools.items() if name != renamed.old},
        renamed.new: version,
    }
    return moved if _table(moved, "tools") == expected else None


def raise_mise(workflow: str) -> tuple[str, int]:
    """Return *workflow* with each mise pin below MINIMUM_MISE raised, and how many."""
    count = 0

    def raised(match: re.Match[str]) -> str:
        nonlocal count
        if _version_key(match["version"]) >= _version_key(MINIMUM_MISE):
            return match[0]
        count += 1
        return f"{match['before']}{MINIMUM_MISE}"

    return _MISE_VERSION.sub(raised, workflow), count


def moved_configs(root: Path) -> dict[Path, Path]:
    """Return the renamed tools' configuration files at *root*, old path to new."""
    return {
        Path(old): Path(new)
        for old, new in (r.config for r in RENAMED if r.config is not None)
        if (root / old).is_file() and not (root / new).exists()
    }


def needs_locking(root: Path, mise_toml: str) -> bool:
    """
    Whether mise.lock must be regenerated once *mise_toml* is written at *root*.

    It does when the tools change, or when the project locks them but has no lock yet.
    """
    path = root / MISE_TOML
    if not path.is_file() or _table(mise_toml, "settings").get("lockfile") is not True:
        return False
    current = _table(path.read_text(encoding="utf-8"), "tools")
    return current != _table(mise_toml, "tools") or not (root / MISE_LOCK).is_file()


def candidate_files(root: Path, *, run: Run = capture) -> list[Path]:
    """List the tracked files under *root* that pin a tool, or mise in a workflow."""
    names = run(["git", "ls-files", "-z"], root).stdout.split("\0")
    return [
        root / name
        for name in names
        if name == MISE_TOML
        or (
            name.startswith(".github/")
            and name.endswith((".yml", ".yaml"))
            and MISE_VERSION_MARKER in (root / name).read_text(encoding="utf-8")
        )
    ]


def _table(text: str, name: str) -> Mapping[str, object]:
    """Return the top-level table *name* of *text*; {} without one, or if malformed."""
    try:
        found = tomllib.loads(text).get(name, {})
    except tomllib.TOMLDecodeError:
        return {}
    return cast("dict[str, object]", found) if isinstance(found, dict) else {}


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))
