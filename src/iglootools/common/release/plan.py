"""Decide which stages of a release are left, from what GitHub has."""

import base64
import json
from dataclasses import dataclass, replace
from enum import StrEnum, auto
from http import HTTPStatus
from pathlib import Path

from iglootools.commonpins.commonreleases import COMMON
from iglootools.foundation.versions import Version, parse_version
from iglootools.pullrequests import pulls
from iglootools.services.github.client import GitHub, GitHubError

PLUGIN_JSON = Path(".claude-plugin") / "plugin.json"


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
