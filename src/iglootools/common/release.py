"""
Cut a release of iglootools/common, as docs/releasing-and-publishing.md describes.

The version bump goes through a pull request merged once green, like any change. Only
then are the two tags made, on the merge commit: `iglootools--v<version>`, which `claude
plugin tag` creates and the plugin installs by, and the plain `v<version>`, which
projects pin the workflows, presets and command by. Both must name the same commit, and
the release checks that they do.

Both the bump and the tags are made in temporary worktrees started from origin's
default branch, so the checkout the release runs from is never switched: it works while
another worktree holds the default branch, or someone works in the checkout.
"""

import base64
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path

from iglootools.git import local, worktree
from iglootools.github import merge, pulls
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.github.events import Opened, Pushed
from iglootools.github.merge import Outcome as MergeOutcome
from iglootools.pins import COMMON, VERSION
from iglootools.process import Run, capture

PLUGIN_JSON = Path(".claude-plugin") / "plugin.json"
_VERSION_FIELD = re.compile(r'("version"\s*:\s*")[^"]*(")')


def version_tuple(version: str) -> tuple[int, ...]:
    """Return an X.Y.Z *version* as integers, which compare in release order."""
    return tuple(int(part) for part in version.split("."))


class VersionFieldError(ValueError):
    """plugin.json has no version field to bump."""

    def __init__(self) -> None:
        """Build the error; it has no fields."""
        super().__init__("no-version-field")


class WrongRepositoryError(ValueError):
    """A release was started in a repository other than iglootools/common."""

    def __init__(self, repository: Repository) -> None:
        """Build the error from the repository the release was started in."""
        super().__init__(repository.slug)
        self.repository = repository


class TagMismatchError(RuntimeError):
    """The plain tag and the plugin tag name different commits."""

    def __init__(self, plain_tag: str, plugin_tag: str) -> None:
        """Build the error from the two tags' names."""
        super().__init__(plain_tag, plugin_tag)
        self.plain_tag = plain_tag
        self.plugin_tag = plugin_tag


def bump(text: str, version: str) -> str:
    """
    Set the version in plugin.json's *text* to *version*, leaving the rest untouched.

    Raises VersionFieldError when *text* has no version field.
    """
    bumped, count = _VERSION_FIELD.subn(rf"\g<1>{version}\g<2>", text, count=1)
    if count != 1:
        raise VersionFieldError
    return bumped


class Stage(StrEnum):
    """A step of a release: the version bump, then each of the two tags."""

    BUMP = "bump"
    PLUGIN_TAG = "plugin-tag"
    PLAIN_TAG = "plain-tag"


class PlanKind(StrEnum):
    """Where a release stands, which decides the stages left to run."""

    FULL = "full"
    RESUME_AFTER_BUMP = "resume-after-bump"
    RESUME_AFTER_PLUGIN_TAG = "resume-after-plugin-tag"
    ALREADY_RELEASED = "already-released"
    INVALID_VERSION = "invalid-version"
    PLAIN_TAG_ALONE = "plain-tag-alone"
    NOT_NEWER = "not-newer"
    TAG_WITHOUT_BUMP = "tag-without-bump"


REFUSALS = frozenset(
    {
        PlanKind.INVALID_VERSION,
        PlanKind.PLAIN_TAG_ALONE,
        PlanKind.NOT_NEWER,
        PlanKind.TAG_WITHOUT_BUMP,
    },
)
"""The kinds a person has to resolve before the release can go on."""


@dataclass(frozen=True)
class Plan:
    """
    What a release still has to do, from what GitHub already has.

    *version* is the release asked for, *current* the default branch's plugin.json
    version. *stages* is empty when the release is complete or refused.
    """

    kind: PlanKind
    version: str
    current: str
    stages: tuple[Stage, ...] = ()

    @property
    def refused(self) -> bool:
        """Tell whether a person has to resolve something before the release goes on."""
        return self.kind in REFUSALS


FULL = (Stage.BUMP, Stage.PLUGIN_TAG, Stage.PLAIN_TAG)


def plan(current: str, version: str, *, plugin_tag: bool, plain_tag: bool) -> Plan:
    """
    Plan the stages left to release *version*.

    *current* is the default branch's plugin.json version, *plugin_tag* and *plain_tag*
    whether `iglootools--v<version>` and `v<version>` exist.

    A release that stopped half way is resumed rather than refused, and one that is
    complete changes nothing. Tags that disagree with plugin.json are left to a person.
    """
    if not VERSION.match(version):
        return Plan(PlanKind.INVALID_VERSION, version, current)
    if plugin_tag and plain_tag:
        return Plan(PlanKind.ALREADY_RELEASED, version, current)
    if version_tuple(current) == version_tuple(version):
        if plain_tag:
            return Plan(PlanKind.PLAIN_TAG_ALONE, version, current)
        if plugin_tag:
            return Plan(
                PlanKind.RESUME_AFTER_PLUGIN_TAG,
                version,
                current,
                (Stage.PLAIN_TAG,),
            )
        return Plan(
            PlanKind.RESUME_AFTER_BUMP,
            version,
            current,
            (Stage.PLUGIN_TAG, Stage.PLAIN_TAG),
        )
    if version_tuple(version) < version_tuple(current):
        return Plan(PlanKind.NOT_NEWER, version, current)
    if plugin_tag or plain_tag:
        return Plan(PlanKind.TAG_WITHOUT_BUMP, version, current)
    return Plan(PlanKind.FULL, version, current, FULL)


def tag_exists(github: GitHub, name: str) -> bool:
    """Tell whether common has the tag *name* on GitHub."""
    try:
        github.get(f"/repos/{COMMON.slug}/git/ref/tags/{name}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return False
        raise
    return True


def remote_version(github: GitHub, branch: str) -> str:
    """
    Return the plugin.json version on *branch* on GitHub.

    Read from GitHub because a stale checkout may lag it.
    """
    content = github.get(f"/repos/{COMMON.slug}/contents/{PLUGIN_JSON}?ref={branch}")
    return str(json.loads(base64.b64decode(content["content"]))["version"])


def plan_from_github(github: GitHub, version: str) -> Plan:
    """Plan the release of *version* from what common's default branch and tags hold."""
    base = pulls.default_branch(github, COMMON)
    return plan(
        remote_version(github, base),
        version,
        plugin_tag=tag_exists(github, f"iglootools--v{version}"),
        plain_tag=tag_exists(github, f"v{version}"),
    )


@dataclass(frozen=True)
class Tagged:
    """A progress event: the release was tagged *plugin_tag* and *plain_tag*."""

    plugin_tag: str
    plain_tag: str


type ReleaseEvent = Pushed | Opened | Tagged | merge.Waiting
"""A step of a release, as it happens."""

type Report = Callable[[ReleaseEvent], None]
"""Receives each event of a release as it happens."""


@dataclass(frozen=True)
class Outcome:
    """
    Whether a release completed, and its bump's pull request.

    *merge* is how merging the bump ended, when there was one to merge: why the release
    stopped, when it did not complete. *fast_forward* is what became of the checkout's
    default branch, *base*, once the release completed.
    """

    pull_number: int | None
    released: bool
    merge: MergeOutcome | None = None
    base: str = ""
    fast_forward: worktree.FastForward | local.GitStepError | None = None


def release(
    root: Path,
    github: GitHub,
    repository: Repository,
    version: str,
    found: Plan,
    *,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> Outcome:
    """
    Run *found*'s stages: bump and merge once green, then tag both ways.

    Works in temporary worktrees of the checkout at *root*, which is never switched.
    Once the release is tagged, deletes the bump's local branch, unless a checkout has
    it, and fast-forwards the checkout's default branch where that is safe.
    """
    if repository != COMMON:
        raise WrongRepositoryError(repository)
    base = pulls.default_branch(github, repository)
    number: int | None = None
    merged: merge.Outcome | None = None
    if Stage.BUMP in found.stages:
        branch = push_bump(root, base, version, run=run, make_dir_fn=make_dir_fn)
        report(Pushed(branch))
        number = pulls.open_pull(
            github,
            repository,
            head=branch,
            base=base,
            title=f"chore: release {version}",
            body=f"Release {version}.",
        )
        report(Opened(repository, number))
        merged = merge.merge_when_green(
            github,
            repository,
            number,
            sleep=sleep,
            now=now,
            report=report,
        )
        if not merged.merged:
            return Outcome(number, released=False, merge=merged)
        if local.checkout_of(root, branch, run=run) is None:
            local.clean_local(root, branch, base, run=run)
    tag_release(
        root,
        base,
        version,
        found.stages,
        report=report,
        run=run,
        make_dir_fn=make_dir_fn,
    )
    return Outcome(
        number,
        released=True,
        merge=merged,
        base=base,
        fast_forward=worktree.fast_forward_where_safe(root, base, run=run),
    )


def push_bump(
    root: Path,
    base: str,
    version: str,
    *,
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> str:
    """
    Push plugin.json bumped to *version* on chore/release-<version>; return the branch.

    The branch starts from origin's *base* in a temporary worktree of *root*, removed
    once pushed. Raises GitStepError with git's message when a step fails, such as a
    branch of that name left by an earlier run.
    """
    branch = f"chore/release-{version}"
    local.git(root, "fetch", "-q", "origin", base, run=run)
    with worktree.temporary_worktree(
        root,
        f"origin/{base}",
        name="release",
        keep_on_failure=False,
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        local.git(work, "switch", "-q", "-c", branch, run=run)
        plugin_json = work / PLUGIN_JSON
        plugin_json.write_text(
            bump(plugin_json.read_text(encoding="utf-8"), version),
            encoding="utf-8",
        )
        local.commit_and_push(
            work,
            [str(PLUGIN_JSON)],
            f"chore: release {version}",
            branch,
            run=run,
        )
    return branch


def tag_release(
    root: Path,
    base: str,
    version: str,
    stages: tuple[Stage, ...],
    *,
    report: Report,
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> None:
    """
    Make the tags *stages* still lack, in a temporary worktree at origin's *base*.

    `claude plugin tag` tags the commit it runs on, with the version its plugin.json
    holds, so it runs on the merged bump; the worktree is removed afterwards.
    """
    if not {Stage.PLUGIN_TAG, Stage.PLAIN_TAG} & set(stages):
        return
    local.git(root, "fetch", "-q", "origin", base, run=run)
    with worktree.temporary_worktree(
        root,
        f"origin/{base}",
        name="release-tags",
        keep_on_failure=False,
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        if Stage.PLUGIN_TAG in stages:
            plugin_tag(work, run=run)
        if Stage.PLAIN_TAG in stages:
            plain_tag(work, version, report=report, run=run)


def plugin_tag(root: Path, *, run: Run) -> None:
    """
    Validate the plugin and tag it with `claude plugin tag --push`, in *root*.

    Raises GitStepError with claude's message when either command fails.
    """
    for command in (
        ["claude", "plugin", "validate", "."],
        ["claude", "plugin", "tag", "--push", "-m", "Release %s"],
    ):
        result = run(command, root)
        if result.returncode != 0:
            raise local.GitStepError(
                local.GitStepFailureKind.COMMAND_FAILED,
                command,
                result.stderr.strip() or result.stdout.strip(),
            )


def plain_tag(root: Path, version: str, *, report: Report, run: Run) -> None:
    """
    Tag the plugin tag's commit v<version>, push it, and check both name one commit.

    Raises TagMismatchError when they name different commits.
    """
    plugin_tag = f"iglootools--v{version}"
    plain_tag = f"v{version}"
    local.git(root, "fetch", "-q", "--tags", run=run)
    local.git(
        root,
        "tag",
        "-a",
        plain_tag,
        "-m",
        f"Release {version}",
        f"{plugin_tag}^{{}}",
        run=run,
    )
    local.git(root, "push", "-q", "origin", plain_tag, run=run)
    commits = {
        local.git(root, "rev-parse", ref, run=run).strip()
        for ref in (f"{plain_tag}^{{}}", f"{plugin_tag}^{{}}")
    }
    if len(commits) != 1:
        raise TagMismatchError(plain_tag, plugin_tag)
    report(Tagged(plugin_tag, plain_tag))
