"""
The rules of git.md a branch's commit messages break, read from `git log`.

Each subject must be a Conventional Commit of a type git.md lists, no fixup may be left
unfolded, while the project is at 0.x no commit may mark itself breaking, with a `!`
or a `BREAKING CHANGE:` footer, no `docs:` commit may change what the project
publishes to its users, such as a website's pages, and each subject fits in 72
characters with no closing period. The rules read the messages and the files changed:
whether a commit is one step, or its body the why, is left to the reviewer.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath


class CommitRule(StrEnum):
    """A rule of git.md a commit message breaks."""

    CONVENTIONAL_COMMIT = "conventional-commit"
    UNFOLDED_FIXUP = "unfolded-fixup"
    BREAKING_BEFORE_1 = "breaking-before-1"
    DOCS_PUBLISHED = "docs-published"
    SUBJECT_LENGTH = "subject-length"
    SUBJECT_PERIOD = "subject-period"


@dataclass(frozen=True)
class Commit:
    """A commit's hash, subject, body and the files it changes, relative to the root."""

    sha: str
    subject: str
    body: str
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class CommitFinding:
    """A broken rule, in the commit *sha*, whose subject is *subject*."""

    sha: str
    subject: str
    rule: CommitRule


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

SUBJECT_MAX_LENGTH = 72
"""How much of a subject GitHub shows before cutting it (git.md › Write the message)."""

_FIELDS = 4
_DOCS = re.compile(r"^docs(?:\([\w./-]+\))?!?: ")
_CONVENTIONAL = re.compile(
    rf"^(?:{'|'.join(TYPES)})(?:\([\w./-]+\))?(?P<breaking>!)?: \S",
)
_FIXUP = re.compile(r"^(?:fixup|squash|amend)! ")
_BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: ", re.MULTILINE)
_RELEASE_TAG = re.compile(r"v(?P<major>\d+)\.\d+\.\d+$")


def parse_log(output: str) -> list[Commit]:
    """Return the commits of `git log --name-only --format=LOG_FORMAT` *output*."""
    commits: list[Commit] = []
    for record in output.split("\x1e"):
        fields = record.split("\x1f")
        if len(fields) == _FIELDS:
            sha, subject, body, files = fields
            commits.append(
                Commit(sha, subject, body.strip(), tuple(files.split())),
            )
    return commits


def is_stable(tags: Iterable[str]) -> bool:
    """
    Whether any of the release *tags* reached is 1.0.0 or later.

    A tag ending in `vX.Y.Z` is a release, whatever comes before it, so a project
    releasing several packages (`plugin--v1.2.0`) counts too; no release is 0.x.
    """
    return any(
        int(match["major"]) >= 1
        for tag in tags
        if (match := _RELEASE_TAG.search(tag)) is not None
    )


def check_commits(
    commits: Iterable[Commit],
    *,
    stable: bool,
    published: Sequence[str] = (),
) -> list[CommitFinding]:
    """
    Return what *commits* break, given whether the project is past 1.0.0.

    *published* holds the globs, relative to the root, of the files users read as the
    project's product, such as a website's pages: a change to one is a `feat:` or a
    `fix:`, which the release workflow ships, and never a `docs:`, which it skips.
    """
    findings: list[CommitFinding] = []
    for commit in commits:
        rules: list[CommitRule] = []
        conventional = _CONVENTIONAL.match(commit.subject)
        if _FIXUP.match(commit.subject):
            rules.append(CommitRule.UNFOLDED_FIXUP)
        elif conventional is None:
            rules.append(CommitRule.CONVENTIONAL_COMMIT)
        breaking = (
            conventional is not None and conventional["breaking"] is not None
        ) or _BREAKING_FOOTER.search(commit.body) is not None
        if breaking and not stable:
            rules.append(CommitRule.BREAKING_BEFORE_1)
        if len(commit.subject) > SUBJECT_MAX_LENGTH:
            rules.append(CommitRule.SUBJECT_LENGTH)
        if commit.subject.endswith("."):
            rules.append(CommitRule.SUBJECT_PERIOD)
        if _DOCS.match(commit.subject) and any(
            PurePosixPath(path).full_match(glob)
            for path in commit.files
            for glob in published
        ):
            rules.append(CommitRule.DOCS_PUBLISHED)
        findings.extend(CommitFinding(commit.sha, commit.subject, r) for r in rules)
    return findings
