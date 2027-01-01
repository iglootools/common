"""
A branch's commits, read from `git log`, and the parts of a Conventional Commit.

What the guidelines ask of a commit's message is in iglootools.standards.commits.
"""

import re
from dataclasses import dataclass

from iglootools.foundation.versions import CommitSha


@dataclass(frozen=True)
class Commit:
    """A commit's hash, subject, body and the files it changes, relative to the root."""

    sha: CommitSha
    subject: str
    body: str
    files: tuple[str, ...] = ()


TYPES = (
    "feat",
    "fix",
    "refactor",
    "style",
    "perf",
    "test",
    "docs",
    "build",
    "ci",
    "chore",
    "revert",
)
"""git.md › Write the subject as a Conventional Commit, and the body as the why."""

LOG_FORMAT = "%x1e%H%x1f%s%x1f%b%x1f"
"""
`git log --name-only --format` for parse_log: each commit starts with RS, its fields
split by US, the last of them the files `--name-only` lists after the message.
"""

_FIELDS = 4
_CONVENTIONAL = re.compile(
    rf"^(?P<type>{'|'.join(TYPES)})(?:\((?P<scope>[\w./-]+)\))?(?P<breaking>!)?:"
    r" (?P<description>\S.*)",
)


def parse_log(output: str) -> list[Commit]:
    """Return the commits of `git log --name-only --format=LOG_FORMAT` *output*."""
    return [
        Commit(CommitSha(sha), subject, body.strip(), tuple(files.split()))
        for record in output.split("\x1e")
        if len(fields := record.split("\x1f")) == _FIELDS
        for sha, subject, body, files in [fields]
    ]


@dataclass(frozen=True)
class ConventionalSubject:
    """The parts of a Conventional Commit's subject; *scope* is empty without one."""

    type: str
    scope: str
    description: str
    breaking: bool
    """Whether a `!` marks the commit as breaking."""


def find_conventional(subject: str) -> ConventionalSubject | None:
    """Return the parts of *subject*, None when it is no Conventional Commit."""
    match = _CONVENTIONAL.match(subject)
    if match is None:
        return None
    return ConventionalSubject(
        match["type"],
        match["scope"] or "",
        match["description"],
        breaking=match["breaking"] is not None,
    )
