"""
What development leaves behind in a checkout: finding it, measuring it, deleting it.

Everything here comes back by itself, from the next build, test or lint. `.venv` is not
here: `iglootools repo python reinstall` deletes and recreates it.
"""

import contextlib
import os
import shutil
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.tools.git.local import git

# Environments and git's own files. Their bytecode is not the project's.
_SKIPPED = frozenset({".venv", ".git", "node_modules"})

_BUILD_DIRS = ("build", "dist")
_TOOL_CACHES = (
    ".grimp_cache",
    ".import_linter_cache",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".rumdl_cache",
)


class LeftoverKind(StrEnum):
    """What a leftover is."""

    BUILD_ARTIFACT = auto()
    TOOL_CACHE = auto()
    BYTECODE = auto()
    EMPTIED_DIRECTORY = auto()
    """A directory that only bytecode keeps: its package was renamed or removed."""


@dataclass(frozen=True)
class Leftover:
    """A file or directory to delete, and the bytes it takes on the disk."""

    kind: LeftoverKind
    path: Path
    size: int


@dataclass(frozen=True)
class Deletion:
    """How deleting a leftover ended: *error* is None when it is gone."""

    leftover: Leftover
    error: OSError | None = None


def find_leftovers(root: Path) -> list[Leftover]:
    """
    List what `clean` deletes in the checkout at *root*, leaving out what git tracks.

    Other checkouts inside it, such as linked worktrees, are left alone. Raises
    GitStepError when git cannot list the files it tracks.
    """
    tracked = _tracked_paths(root)
    found = [
        *((LeftoverKind.BUILD_ARTIFACT, root / name) for name in _BUILD_DIRS),
        *((LeftoverKind.BUILD_ARTIFACT, p) for p in sorted(root.glob("*.egg-info"))),
        *((LeftoverKind.TOOL_CACHE, root / name) for name in _TOOL_CACHES),
        *_scan(root).found,
    ]
    return [
        Leftover(kind, path, disk_usage(path))
        for kind, path in found
        if os.path.lexists(path) and path not in tracked
    ]


def _tracked_paths(root: Path) -> frozenset[Path]:
    """Return the files git tracks in *root*, and the directories that hold them."""
    names = [name for name in git(root, "ls-files", "-z").split("\0") if name]
    return frozenset(
        root / path for name in names for path in (Path(name), *Path(name).parents)
    )


@dataclass(frozen=True)
class _Scan:
    """The bytecode under a directory, and whether there is nothing else in it."""

    found: tuple[tuple[LeftoverKind, Path], ...]
    is_only_bytecode: bool


def _scan(directory: Path) -> _Scan:
    entries = _entries(directory)
    bytecode = [entry for entry in entries if _is_bytecode(entry)]
    others = [entry for entry in entries if not _is_bytecode(entry)]
    below = {entry: _scan(entry) for entry in others if _is_to_scan(entry)}
    found = (
        *((LeftoverKind.BYTECODE, entry) for entry in bytecode),
        *(
            item
            for entry, scan in below.items()
            for item in (
                ((LeftoverKind.EMPTIED_DIRECTORY, entry),)
                if scan.is_only_bytecode
                else scan.found
            )
        ),
    )
    return _Scan(
        found,
        is_only_bytecode=bool(found)
        and all(entry in below and below[entry].is_only_bytecode for entry in others),
    )


def _entries(directory: Path) -> list[Path]:
    # A checkout in use changes meanwhile: what is gone needs no cleaning.
    try:
        return sorted(directory.iterdir())
    except FileNotFoundError:
        return []


def _is_bytecode(path: Path) -> bool:
    return path.name == "__pycache__" or path.suffix == ".pyc"


def _is_to_scan(path: Path) -> bool:
    return (
        path.is_dir(follow_symlinks=False)
        and path.name not in _SKIPPED
        and not (path / ".git").exists()
    )


def disk_usage(path: Path) -> int:
    """
    Return the bytes *path* takes on the disk, with all it contains.

    Sparse files count for what they use, and links are not followed. What disappears
    meanwhile counts for nothing.
    """
    inside = (
        Path(directory, name)
        for directory, subdirectories, files in os.walk(path)
        for name in (*subdirectories, *files)
    )
    return sum(_allocated(entry) for entry in (path, *inside))


def _allocated(path: Path) -> int:
    try:
        return path.lstat().st_blocks * 512
    except FileNotFoundError:
        return 0


def delete(
    leftovers: Sequence[Leftover],
    *,
    remove: Callable[[Path], None] | None = None,
) -> list[Deletion]:
    """Delete each of *leftovers*, going on after one that cannot be deleted."""
    return [_delete(leftover, remove or _remove) for leftover in leftovers]


def _delete(leftover: Leftover, remove: Callable[[Path], None]) -> Deletion:
    try:
        remove(leftover.path)
    except OSError as error:
        return Deletion(leftover, error)
    return Deletion(leftover)


def _remove(path: Path) -> None:
    with contextlib.suppress(FileNotFoundError):
        if path.is_dir(follow_symlinks=False):
            shutil.rmtree(path)
        else:
            path.unlink()


def total_size(leftovers: Iterable[Leftover]) -> int:
    """Return the bytes that deleting *leftovers* frees."""
    return sum(leftover.size for leftover in leftovers)
