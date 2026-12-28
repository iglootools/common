"""
Where a project pins iglootools/common, and how to move every pin to a release.

A project pins common in three ways, each matched below: a reusable workflow by commit
SHA with the tag in a trailing comment, the `iglootools` command by tag as a dev
dependency (`git+…@vX.Y.Z`), and a Renovate preset by tag.
"""

import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from iglootools.github.client import GitHub, GitHubError, GitHubErrorKind, Repository
from iglootools.versions import CommitSha, InvalidVersionError, Version, parse_version

COMMON = Repository("iglootools", "common")
_TAG = r"v\d+\.\d+\.\d+"
_WORKFLOW = re.compile(
    rf"(uses:\s*iglootools/common/\.github/workflows/[\w.-]+\.ya?ml@)[0-9a-f]{{40}}"
    rf"(\s*#\s*){_TAG}",
)
_GIT_URL = re.compile(rf"(git\+https://github\.com/iglootools/common(?:\.git)?@){_TAG}")
_PRESET = re.compile(rf"(github>iglootools/common//renovate/[\w-]+#){_TAG}")

_REFERENCE = re.compile(
    r"iglootools/common(?:\.git)?(?:/[\w./-]*)?[@#](?P<ref>v\d+\.\d+\.\d+\b|[0-9a-f]{40}\b)",
)
"""Any pin on common, spelled any way: broader than the rewrite on purpose, so a pin the
rewrite does not recognise is found rather than silently left behind."""
_TAG_COMMENT = re.compile(r"#\s*v(?P<version>\d+\.\d+\.\d+)\b")
_LOCKED = re.compile(
    r"iglootools/common\?rev=v(?P<version>\d+\.\d+\.\d+)#(?P<sha>[0-9a-f]{40})",
)
_ANY_VERSION = Version(0, 0, 0)
_ANY_SHA = CommitSha("0" * 40)
SKIPPED = ("uv.lock", "mise.lock", ".mise/locks/")
"""Lock files, which their own tools regenerate rather than adopt rewriting them."""

type Run = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class Rewrite:
    """
    A file's text as adopting leaves it: its pins moved, and its renamed commands.

    *changed* counts the pins moved, *renamed* the renamed commands rewritten.
    """

    text: str
    changed: int
    renamed: int = 0


def rewrite(text: str, version: Version, sha: CommitSha) -> Rewrite:
    """Move every pin on common in *text* to *version* (tags) and *sha* (workflows)."""
    tag = version.tag
    substitutions = [
        (_WORKFLOW, rf"\g<1>{sha}\g<2>{tag}"),
        (_GIT_URL, rf"\g<1>{tag}"),
        (_PRESET, rf"\g<1>{tag}"),
    ]
    changed = 0
    for pattern, replacement in substitutions:
        text, count = pattern.subn(replacement, text)
        changed += count
    return Rewrite(text, changed)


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


def candidate_files(root: Path, *, run: Run = capture) -> list[Path]:
    """
    Every file git tracks under *root* that mentions common, lock files aside.

    No list of file names: a pin in a file nobody thought to list is still found.
    """
    names = run(["git", "ls-files", "-z"], root).stdout.split("\0")
    return [
        root / name
        for name in names
        if name and not name.startswith(SKIPPED) and _mentions_common(root / name)
    ]


def _mentions_common(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError, OSError:
        return False
    return "iglootools/common" in text


@dataclass(frozen=True)
class Reference:
    """One pin on common: where it is, the release it names, and its commit if a SHA."""

    path: Path
    line: int
    version: Version | None
    sha: CommitSha | None
    movable: bool
    """Whether adopt's rewrite would move it."""


def references(path: Path, text: str) -> list[Reference]:
    """Every pin on common in *text*, found by the broad patterns."""
    return [
        reference
        for number, line in enumerate(text.splitlines(), start=1)
        for reference in _line_references(path, number, line)
    ]


def _line_references(path: Path, number: int, line: str) -> list[Reference]:
    refs = [m["ref"] for m in _REFERENCE.finditer(line)]
    movable = rewrite(line, _ANY_VERSION, _ANY_SHA).changed >= len(refs)
    comment = _TAG_COMMENT.search(line)
    commented = parse_version(comment["version"]) if comment else None
    return [
        Reference(path, number, parse_version(ref[1:]), None, movable)
        if ref.startswith("v")
        else Reference(path, number, commented, CommitSha(ref), movable)
        for ref in refs
    ]


@dataclass(frozen=True)
class Locked:
    """The release and commit uv.lock resolved the iglootools command to."""

    version: Version
    sha: CommitSha


def locked(uv_lock: str) -> Locked | None:
    """Return what uv.lock resolved the iglootools command to, or None if not there."""
    match _LOCKED.search(uv_lock):
        case None:
            return None
        case found:
            return Locked(parse_version(found["version"]), CommitSha(found["sha"]))


def problems(found: Sequence[Reference], lock: Locked | None, root: Path) -> list[str]:
    """List what is wrong with the pins: one a rewrite misses, or two that disagree."""

    def where(reference: Reference) -> str:
        return f"{reference.path.relative_to(root)}:{reference.line}"

    versions = sorted(
        {r.version for r in found if r.version is not None}
        | ({lock.version} if lock else set()),
    )
    disagreement = [
        f"the pins name different releases: {', '.join(map(str, versions))}",
        *(f"  {where(r)}: {r.version.tag}" for r in found if r.version is not None),
        *([f"  uv.lock: {lock.version.tag}"] if lock else []),
    ]
    return [
        *(
            f"{where(r)}: adopt would not move this pin; teach pins.rewrite its"
            " spelling"
            for r in found
            if not r.movable
        ),
        *(
            f"{where(r)}: pinned by SHA with no `# vX.Y.Z` comment naming its release"
            for r in found
            if r.sha is not None and r.version is None
        ),
        *(disagreement if len(versions) > 1 else []),
        *(
            f"{where(r)}: {r.sha[:12]} is not {lock.version.tag}'s commit "
            f"{lock.sha[:12]}, which uv.lock records"
            for r in found
            if lock is not None and r.sha is not None and r.sha != lock.sha
        ),
    ]


def scan(root: Path, *, run: Run = capture) -> tuple[list[Reference], Locked | None]:
    """Every pin on common in the project at *root*, and what uv.lock resolved."""
    found = [
        reference
        for path in candidate_files(root, run=run)
        for reference in references(path, path.read_text(encoding="utf-8"))
    ]
    uv_lock = root / "uv.lock"
    return found, locked(
        uv_lock.read_text(encoding="utf-8"),
    ) if uv_lock.is_file() else None


def latest_release(github: GitHub) -> Version | None:
    """
    Return the newest release of common, None when it has none.

    A release is a `vX.Y.Z` tag, the one projects pin; the newest is the highest
    version, not the latest tagged. Raises GitHubError when the tags cannot be listed.
    """
    names = [str(tag["name"]) for tag in github.get_all(f"/repos/{COMMON.slug}/tags")]
    versions = [
        version for name in names if (version := _tagged_version(name)) is not None
    ]
    return max(versions, default=None)


def _tagged_version(tag: str) -> Version | None:
    """Return the version the release tag *tag* names; None for any other tag."""
    if not tag.startswith("v"):
        return None
    try:
        return parse_version(tag.removeprefix("v"))
    except InvalidVersionError:
        return None


def tag_commit(github: GitHub, version: Version) -> CommitSha:
    """
    Return the commit common's `v<version>` tag points at, through an annotated tag.

    Raises GitHubError, with status 404, when common has no such release.
    """
    try:
        ref = github.get(f"/repos/{COMMON.slug}/git/ref/tags/{version.tag}")["object"]
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        raise GitHubError(
            GitHubErrorKind.REQUEST_FAILED,
            f"{COMMON.slug} has no release {version.tag}",
            HTTPStatus.NOT_FOUND,
        ) from None
    if ref["type"] == "tag":
        ref = github.get(f"/repos/{COMMON.slug}/git/tags/{ref['sha']}")["object"]
    return CommitSha(str(ref["sha"]))


@dataclass(frozen=True)
class PinLint:
    """
    What `lint-common-pins` found in one project.

    *count* pins on common, all at *release* when *issues* is empty (empty when the
    project has none); *locked* when uv.lock was checked too.
    """

    count: int
    release: str
    locked: bool
    issues: list[str]


def lint(root: Path, *, run: Run = capture) -> PinLint:
    """Check the pins on common in the project at *root*, as `lint-common-pins` does."""
    found, lock = scan(root, run=run)
    issues = problems(found, lock, root)
    releases = sorted(
        {reference.version for reference in found if reference.version is not None},
    )
    return PinLint(
        len(found),
        str(releases[0]) if releases and not issues else "",
        lock is not None,
        issues,
    )
