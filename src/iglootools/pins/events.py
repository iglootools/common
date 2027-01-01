"""What adopting a release is doing, reported as it happens."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from iglootools.pins import callers
from iglootools.projectfacts.locks import Lock
from iglootools.pullrequests import watch
from iglootools.pullrequests.events import Branched, Opened, Pushed
from iglootools.standards.setup import fixing
from iglootools.standards.setup.findings import SetupRule
from iglootools.tools.git import local, worktree


@dataclass(frozen=True)
class FileChanged:
    """A progress event: adopt moved *pins* pins and *renamed* old names in *path*."""

    path: Path
    pins: int
    renamed: int


@dataclass(frozen=True)
class FileAdded:
    """A progress event: adopt added what *kind* names in *path*."""

    path: Path
    kind: callers.AdditionKind


@dataclass(frozen=True)
class ConfigMoved:
    """A progress event: adopt moved a renamed tool's configuration to *path*."""

    old: Path
    path: Path


@dataclass(frozen=True)
class FileFixed:
    """A progress event: adopt corrected what *rules* report in *path*."""

    path: Path
    rules: tuple[SetupRule, ...]


@dataclass(frozen=True)
class Locking:
    """A progress event: adopt is regenerating *lock*."""

    lock: Lock


@dataclass(frozen=True)
class Finishing:
    """A progress event: adopt is running every check of *family* that writes."""

    family: str


@dataclass(frozen=True)
class FinishingFailed:
    """A progress event: a check of *family* failed, its last lines *said*."""

    family: str
    said: str


@dataclass(frozen=True)
class FastForwarded:
    """A progress event: after the merge, *base* was fast-forwarded, or left alone."""

    base: str
    result: worktree.FastForward | local.GitStepError


type AdoptEvent = (
    Branched
    | Pushed
    | Opened
    | FileChanged
    | FileAdded
    | FileFixed
    | ConfigMoved
    | Locking
    | Finishing
    | FinishingFailed
    | FastForwarded
    | watch.Waiting
)
"""A step of an adopt, as it happens."""


type Report = Callable[[AdoptEvent], None]
"""Receives each event of an adopt as it happens."""


def fixed_files(fixes: fixing.SetupFixPlan) -> list[FileFixed]:
    """Return an event per file *fixes* changes, with the rules it is changed for."""
    return [
        FileFixed(
            path,
            tuple(sorted({f.rule for f in fixes.fixed if f.path == path})),
        )
        for path in fixes.changed
    ]
