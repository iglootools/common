"""
Which tracked files each check reads, and which files no check reads.

Each check declares its files in the registry (`Check.files`). This module resolves
that declaration against the project: it matches the globs over the tracked files,
and reads what the tool's own configuration adds, such as the plugins and excludes of
dprint.json. A check with no fixed set of files, such as a test suite, has none.
"""

import tomllib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path, PurePosixPath
from typing import cast

from iglootools.foundation import jsonc
from iglootools.standards.checks.model import Check, Context, Finder
from iglootools.standards.shell.lint import shell_scripts

type FindScriptsFn = Callable[[Path], list[Path]]
"""Finds the shell scripts under a root, as `repo checks lint shell` does."""

DPRINT_CONFIG = "dprint.json"
RUMDL_CONFIG = ".rumdl.toml"

DPRINT_PLUGINS: dict[str, tuple[str, ...]] = {
    "json": ("**/*.json", "**/*.jsonc"),
    "toml": ("**/*.toml",),
    "yaml": ("**/*.yml", "**/*.yaml"),
    "dockerfile": ("**/Dockerfile", "**/*.dockerfile", "**/*.Dockerfile"),
    "markdown": ("**/*.md",),
    "typescript": ("**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx", "**/*.mjs"),
}
"""The files each dprint plugin formats, by a word of the plugin's name."""


@dataclass(frozen=True)
class CheckFiles:
    """A check, with the globs it reads and the tracked files they match."""

    check: Check
    globs: tuple[str, ...]
    exclude: tuple[str, ...]
    paths: tuple[str, ...] | None
    """The tracked files it reads, sorted; None when they are no fixed set."""


@dataclass(frozen=True)
class Coverage:
    """Every check with its files, and the tracked files no check reads."""

    checks: tuple[CheckFiles, ...]
    uncovered: tuple[str, ...]


class ToolConfigError(ValueError):
    """A tool's configuration file, read for the files it covers, is malformed."""

    def __init__(self, path: str) -> None:
        """Build the error from the file's path, relative to the root."""
        super().__init__(f"cannot read {path}")
        self.path = path


def compute_coverage(
    checks: Sequence[Check],
    context: Context,
    *,
    find_scripts: FindScriptsFn = shell_scripts,
) -> Coverage:
    """
    Return the files each of *checks* reads, and the tracked files none reads.

    Raises ToolConfigError when dprint.json or .rumdl.toml cannot be read.
    """
    resolved = tuple(
        _resolve(check, context, find_scripts=find_scripts) for check in checks
    )
    covered = {path for found in resolved for path in found.paths or ()}
    return Coverage(
        resolved,
        tuple(sorted(path for path in context.tracked if path not in covered)),
    )


def file_type(path: str) -> str:
    """Return what a file is, for grouping: its suffix, or its name when it has none."""
    name = PurePosixPath(path)
    return name.suffix or name.name


def group_by_type(paths: Iterable[str]) -> dict[str, list[str]]:
    """Return *paths* grouped by file type, the most numerous type first."""
    grouped = {
        kind: list(members)
        for kind, members in groupby(sorted(paths, key=file_type), key=file_type)
    }
    return dict(sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0])))


def is_match(path: str, globs: Iterable[str], exclude: Iterable[str]) -> bool:
    """Whether a glob matches *path* and no exclude does."""
    return any(_matches(path, glob) for glob in globs) and not any(
        _matches(path, pattern) for pattern in exclude
    )


def _matches(path: str, pattern: str) -> bool:
    """Whether *pattern*, a glob over the whole path or a directory, matches *path*."""
    directory = pattern.rstrip("/")
    return (
        path == directory
        or path.startswith(f"{directory}/")
        or PurePosixPath(path).full_match(directory)
    )


def _resolve(
    check: Check,
    context: Context,
    *,
    find_scripts: FindScriptsFn,
) -> CheckFiles:
    files = check.files
    if files is None:
        return CheckFiles(check, (), (), None)
    match files.finder:
        case Finder.GLOBS:
            return _globbed(check, files.globs, files.exclude, context.tracked)
        case Finder.DPRINT:
            globs, exclude = _dprint(context.root)
            return _globbed(check, globs, exclude, context.tracked)
        case Finder.RUMDL:
            exclude = (*files.exclude, *_rumdl_exclude(context.root))
            return _globbed(check, files.globs, exclude, context.tracked)
        case Finder.SHELL:
            scripts = sorted(path.as_posix() for path in find_scripts(context.root))
            return CheckFiles(check, files.globs, files.exclude, tuple(scripts))


def _globbed(
    check: Check,
    globs: tuple[str, ...],
    exclude: tuple[str, ...],
    tracked: Iterable[str],
) -> CheckFiles:
    paths = sorted(path for path in tracked if is_match(path, globs, exclude))
    return CheckFiles(check, globs, exclude, tuple(paths))


def _dprint(root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return the globs dprint.json's plugins format, and its excludes."""
    path = root / DPRINT_CONFIG
    try:
        config = jsonc.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ToolConfigError(DPRINT_CONFIG) from error
    if not isinstance(config, dict):
        raise ToolConfigError(DPRINT_CONFIG)
    table = cast("dict[str, object]", config)
    plugins = [plugin.lower() for plugin in _strings(table, "plugins", DPRINT_CONFIG)]
    globs = tuple(
        glob
        for word, word_globs in DPRINT_PLUGINS.items()
        if any(word in plugin for plugin in plugins)
        for glob in word_globs
    )
    includes = _strings(table, "includes", DPRINT_CONFIG)
    return includes or globs, _strings(table, "excludes", DPRINT_CONFIG)


def _rumdl_exclude(root: Path) -> tuple[str, ...]:
    """Return the exclude of .rumdl.toml, at its top level or under [global]."""
    path = root / RUMDL_CONFIG
    if not path.is_file():
        return ()
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ToolConfigError(RUMDL_CONFIG) from error
    nested = config.get("global", {})
    table = cast("dict[str, object]", nested if isinstance(nested, dict) else {})
    return _strings(config, "exclude", RUMDL_CONFIG) or _strings(
        table,
        "exclude",
        RUMDL_CONFIG,
    )


def _strings(table: dict[str, object], key: str, path: str) -> tuple[str, ...]:
    """Return the list of strings at *key*, empty when absent; raise when not a list."""
    value = table.get(key, [])
    if not isinstance(value, list):
        raise ToolConfigError(path)
    return tuple(str(item) for item in cast("list[object]", value))
