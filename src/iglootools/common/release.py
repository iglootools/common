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
from dataclasses import dataclass, replace
from enum import StrEnum, auto
from http import HTTPStatus
from pathlib import Path

from iglootools.git import local, worktree
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.pins import COMMON
from iglootools.process import Run, capture
from iglootools.pullrequests import landing, merge, pulls, watch
from iglootools.pullrequests.events import Opened, Pushed
from iglootools.pullrequests.merge import Outcome as MergeOutcome
from iglootools.versions import Version, parse_version

PLUGIN_JSON = Path(".claude-plugin") / "plugin.json"
_VERSION_FIELD = re.compile(r'("version"\s*:\s*")[^"]*(")')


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


def bump(text: str, version: Version) -> str:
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

    BUMP = auto()
    PLUGIN_TAG = auto()
    PLAIN_TAG = auto()


class PlanKind(StrEnum):
    """Where a release stands, which decides the stages left to run."""

    FULL = auto()
    RESUME_BUMP = auto()
    BUMP_CLOSED = auto()
    RESUME_AFTER_BUMP = auto()
    RESUME_AFTER_PLUGIN_TAG = auto()
    ALREADY_RELEASED = auto()
    PLAIN_TAG_ALONE = auto()
    NOT_NEWER = auto()
    TAG_WITHOUT_BUMP = auto()


REFUSALS = frozenset(
    {
        PlanKind.BUMP_CLOSED,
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
    version. *stages* is empty when the release is complete or refused. *pull_number* is
    the bump's pull request an earlier run left, open (RESUME_BUMP) or closed without
    merging (BUMP_CLOSED).
    """

    kind: PlanKind
    version: Version
    current: Version
    stages: tuple[Stage, ...] = ()
    pull_number: int | None = None

    @property
    def refused(self) -> bool:
        """Tell whether a person has to resolve something before the release goes on."""
        return self.kind in REFUSALS


FULL = (Stage.BUMP, Stage.PLUGIN_TAG, Stage.PLAIN_TAG)


def plan(
    current: Version,
    version: Version,
    *,
    plugin_tag: bool,
    plain_tag: bool,
) -> Plan:
    """
    Plan the stages left to release *version*.

    *current* is the default branch's plugin.json version, *plugin_tag* and *plain_tag*
    whether `iglootools--v<version>` and `v<version>` exist.

    A release that stopped half way is resumed rather than refused, and one that is
    complete changes nothing. Tags that disagree with plugin.json are left to a person.
    """
    if plugin_tag and plain_tag:
        return Plan(PlanKind.ALREADY_RELEASED, version, current)
    if current == version:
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
    if version < current:
        return Plan(PlanKind.NOT_NEWER, version, current)
    if plugin_tag or plain_tag:
        return Plan(PlanKind.TAG_WITHOUT_BUMP, version, current)
    return Plan(PlanKind.FULL, version, current, FULL)


def continue_bump(found: Plan, state: pulls.PullState, number: int | None) -> Plan:
    """
    Return *found*, a full release, as the bump's latest pull request leaves it.

    An open one is resumed, and one closed without merging refused, since someone
    closed it on purpose. One that merged while plugin.json is still behind was undone
    since: the bump is made again.
    """
    match state:
        case pulls.PullState.OPEN:
            return replace(found, kind=PlanKind.RESUME_BUMP, pull_number=number)
        case pulls.PullState.CLOSED:
            return replace(
                found,
                kind=PlanKind.BUMP_CLOSED,
                stages=(),
                pull_number=number,
            )
        case pulls.PullState.NONE | pulls.PullState.MERGED:
            return found


def bump_branch(version: Version) -> str:
    """Return the name of the branch that bumps plugin.json to *version*."""
    return f"chore/release-{version}"


def tag_exists(github: GitHub, name: str) -> bool:
    """Tell whether common has the tag *name* on GitHub."""
    try:
        github.get(f"/repos/{COMMON.slug}/git/ref/tags/{name}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return False
        raise
    return True


def remote_version(github: GitHub, branch: str) -> Version:
    """
    Return the plugin.json version on *branch* on GitHub.

    Read from GitHub because a stale checkout may lag it.
    """
    content = github.get(f"/repos/{COMMON.slug}/contents/{PLUGIN_JSON}?ref={branch}")
    manifest = json.loads(base64.b64decode(content["content"]))
    return parse_version(str(manifest["version"]))


def plan_from_github(github: GitHub, version: Version) -> Plan:
    """
    Plan the release of *version* from what GitHub holds.

    That is common's default branch and tags, and the pull request of the bump.
    """
    base = pulls.default_branch(github, COMMON)
    found = plan(
        remote_version(github, base),
        version,
        plugin_tag=tag_exists(github, version.plugin_tag),
        plain_tag=tag_exists(github, version.tag),
    )
    if found.kind is not PlanKind.FULL:
        return found
    state, number = pulls.latest_pull(github, COMMON, bump_branch(version))
    return continue_bump(found, state, number)


@dataclass(frozen=True)
class Tagged:
    """A progress event: the release was tagged *plugin_tag* and *plain_tag*."""

    plugin_tag: str
    plain_tag: str


type ReleaseEvent = Pushed | Opened | Tagged | watch.Waiting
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
    version: Version,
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

    A bump whose pull request is open already is waited for, not made again.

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
        branch = bump_branch(version)
        number = found.pull_number
        if number is None:
            push_bump(root, base, version, run=run, make_dir_fn=make_dir_fn)
            report(Pushed(branch))
            number = landing.propose(
                github,
                repository,
                head=branch,
                base=base,
                title=f"chore: release {version}",
                body=f"Release {version}.",
                report=report,
            )
        else:
            report(Opened(repository, number, resumed=True))
        # The default branch is fast-forwarded last, once the tags are made.
        merged = landing.land(
            root,
            github,
            repository,
            number,
            branch=branch,
            base=base,
            skip_fast_forward=True,
            report=report,
            sleep=sleep,
            now=now,
            run=run,
        ).merge
        if not merged.merged:
            return Outcome(number, released=False, merge=merged)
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
    version: Version,
    *,
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> None:
    """
    Push plugin.json bumped to *version* on the bump's branch.

    The branch starts from origin's *base*, or from what an earlier run left of it, in a
    temporary worktree of *root*, removed once pushed. Raises GitStepError with git's
    message when a step fails.
    """
    branch = bump_branch(version)
    with worktree.worktree_at_base(
        root,
        base,
        name="release",
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        start = worktree.read_start(work, branch, run=run)
        worktree.switch_to(work, branch, start, run=run)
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


def tag_release(
    root: Path,
    base: str,
    version: Version,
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
    with worktree.worktree_at_base(
        root,
        base,
        name="release-tags",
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


def plain_tag(root: Path, version: Version, *, report: Report, run: Run) -> None:
    """
    Tag the plugin tag's commit v<version>, push it, and check both name one commit.

    Raises TagMismatchError when they name different commits.
    """
    plugin_tag = version.plugin_tag
    plain_tag = version.tag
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
