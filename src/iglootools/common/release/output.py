"""
The wording of releasing common, for the CLI modules to print.

Only CLI code imports this module: release returns kinds and fields, and reports
events as values; these functions turn them into the unindented text a user reads.
"""

from iglootools.common.release.bumping import VersionFieldError
from iglootools.common.release.events import ReleaseEvent, Tagged
from iglootools.common.release.plan import (
    PLUGIN_JSON,
    Plan as ReleasePlan,
    PlanKind,
    Stage,
    bump_branch,
)
from iglootools.common.release.releasing import (
    Outcome as ReleaseOutcome,
    WrongRepositoryError,
)
from iglootools.common.release.tagging import TagMismatchError
from iglootools.commonpins.commonreleases import COMMON
from iglootools.foundation.versions import Version
from iglootools.pullrequests.events import Opened, Pushed
from iglootools.pullrequests.output import format_event, format_merge_outcome
from iglootools.pullrequests.watch import Waiting
from iglootools.services.github.client import GitHubError
from iglootools.tools.git.local import GitStepError
from iglootools.tools.git.output import format_fast_forward, format_git_step_error


def format_release_failure(
    error: GitHubError
    | GitStepError
    | VersionFieldError
    | WrongRepositoryError
    | TagMismatchError,
) -> str:
    """Return what stopped a release."""
    match error:
        case GitHubError():
            return error.detail
        case GitStepError():
            return format_git_step_error(error)
        case VersionFieldError():
            return "plugin.json has no version field"
        case WrongRepositoryError():
            return f"releases are cut in {COMMON.slug}, not {error.repository.slug}"
        case TagMismatchError():
            return f"{error.plain_tag} and {error.plugin_tag} name different commits"


def format_release_event(event: ReleaseEvent) -> str:
    """Return the progress line for one step of a release."""
    match event:
        case Pushed() | Opened() | Waiting():
            return format_event(event)
        case Tagged():
            return f"Tagged {event.plugin_tag} and {event.plain_tag}"


def format_release_outcome(outcome: ReleaseOutcome, version: Version) -> str:
    """Return how the release of *version* ended, as a clause."""
    if not outcome.released:
        return format_merge_outcome(outcome.merge) if outcome.merge else ""
    said = (
        format_fast_forward(outcome.base, outcome.fast_forward)
        if outcome.fast_forward is not None
        else ""
    )
    return f"released {version}; {said}"


def format_release_plan(found: ReleasePlan) -> str:
    """Return where the release stands, or why it cannot go on, as a clause."""
    version, current = found.version, found.current
    match found.kind:
        case PlanKind.FULL:
            return f"releasing {version}, after {current}"
        case PlanKind.RESUME_BUMP:
            return f"resuming: the bump is open in #{found.pull_number}"
        case PlanKind.BUMP_CLOSED:
            return (
                f"#{found.pull_number}, which bumps to {version}, was closed without "
                "merging; reopen it to release"
            )
        case PlanKind.RESUME_AFTER_BUMP:
            return "resuming: the bump has merged"
        case PlanKind.RESUME_AFTER_PLUGIN_TAG:
            return f"resuming: {version.plugin_tag} exists"
        case PlanKind.ALREADY_RELEASED:
            return f"{version} is already released"
        case PlanKind.PLAIN_TAG_ALONE:
            return f"{version.tag} exists without {version.plugin_tag}"
        case PlanKind.NOT_NEWER:
            return f"{version} is not newer than the current {current}"
        case PlanKind.TAG_WITHOUT_BUMP:
            return f"a {version} tag exists, but plugin.json is still {current}"


def format_release_steps(found: ReleasePlan) -> list[str]:
    """Return what a release would do for *found*, one step per line."""
    said = format_release_plan(found)
    return [
        said[0].upper() + said[1:] + ".",
        *(line for stage in found.stages for line in _stage_lines(stage, found)),
        "Would fast-forward the checkout's default branch, where that is safe.",
    ]


def _stage_lines(stage: Stage, found: ReleasePlan) -> list[str]:
    version = found.version
    merging = "Would merge it once every check has passed, then delete the branch."
    match stage:
        case Stage.BUMP if found.pull_number is not None:
            return [merging]
        case Stage.BUMP:
            return [
                (
                    f"Would create {bump_branch(version)} from the default branch, "
                    "up to date, or continue the one an earlier run left, in a "
                    "temporary worktree."
                ),
                (
                    f"Would set {PLUGIN_JSON} to {version}, commit, push and open a "
                    "pull request."
                ),
                merging,
            ]
        case Stage.PLUGIN_TAG:
            return [
                (
                    "Would run `claude plugin validate .` and "
                    "`claude plugin tag --push` on the default branch, in a "
                    f"temporary worktree, creating {version.plugin_tag}."
                ),
            ]
        case Stage.PLAIN_TAG:
            return [
                (
                    f"Would tag {version.plugin_tag}'s commit {version.tag}, push it, "
                    "and check both tags name it."
                ),
            ]
