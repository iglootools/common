"""
The wording of the common group's results and progress, for the CLI modules to print.

Only CLI code imports this module: adopt and release return kinds and fields, and
report events as values; these functions turn them into the unindented text a user
reads.
"""

from iglootools.common.adopt import (
    AdoptEvent,
    FastForwarded,
    FileAdded,
    FileChanged,
    Locking,
    Outcome as AdoptOutcome,
    OutcomeKind,
    Result,
)
from iglootools.common.plugin import PluginError
from iglootools.common.release import Outcome as ReleaseOutcome, ReleaseEvent, Tagged
from iglootools.github.client import GitHubError
from iglootools.github.events import Branched, Opened, Pushed
from iglootools.github.local import GitStepError
from iglootools.github.merge import Waiting
from iglootools.github.output import (
    format_event,
    format_fast_forward,
    format_merge_outcome,
)
from iglootools.workspace.parallel import CancelledError


def format_counts(pins: int, renamed: int) -> str:
    """Return what changed in a file: "1 pin(s)", "2 renamed command(s)", or both."""
    return " and ".join(
        [
            *([f"{pins} pin(s)"] if pins else []),
            *([f"{renamed} renamed command(s)"] if renamed else []),
        ],
    )


def format_adopt_event(event: AdoptEvent) -> str:
    """Return the progress line for one step of an adopt."""
    match event:
        case Branched() | Pushed() | Opened() | Waiting():
            return format_event(event)
        case FileChanged():
            return f"Changed {format_counts(event.pins, event.renamed)} in {event.path}"
        case FileAdded():
            return f"Added {event.what} in {event.path}"
        case Locking():
            return "Updating uv.lock"
        case FastForwarded():
            said = format_fast_forward(event.base, event.result)
            return said[0].upper() + said[1:]


def format_adopt_result(result: Result) -> str:
    """Return how an adopt ended, in a word or two."""
    match result:
        case Result.MERGED:
            return "merged"
        case Result.UP_TO_DATE:
            return "up to date"
        case Result.OPENED:
            return "opened"
        case Result.REFUSED:
            return "refused"


def format_adopt_outcome(outcome: AdoptOutcome) -> str:
    """Return why an adopt ended as it did, as a clause."""
    match outcome.kind:
        case OutcomeKind.ALREADY_MERGED:
            return f"already merged in #{outcome.pull_number}"
        case OutcomeKind.CLOSED_UNMERGED:
            return (
                f"#{outcome.pull_number} was closed without merging; reopen it or "
                f"delete {outcome.branch}"
            )
        case OutcomeKind.NEWER_PIN:
            return (
                f"the project already pins the newer {outcome.version}; not moving back"
            )
        case OutcomeKind.ALREADY_ON_RELEASE:
            return f"already on iglootools {outcome.version}"
        case OutcomeKind.NOT_MERGED:
            return "opened, not merged (--no-merge)"
        case OutcomeKind.MERGE_ENDED:
            return _merged_then(outcome)
        case OutcomeKind.INTERRUPTED | OutcomeKind.FAILED:
            return format_adopt_failure(outcome.error) if outcome.error else ""


def _merged_then(outcome: AdoptOutcome) -> str:
    merged = format_merge_outcome(outcome.merge) if outcome.merge else ""
    if outcome.fast_forward is None:
        return merged
    return f"{merged}; {format_fast_forward(outcome.base, outcome.fast_forward)}"


def format_adopt_failure(
    error: GitHubError | GitStepError | CancelledError | PluginError,
) -> str:
    """
    Return what stopped an adopt, followed by the notes added to *error*.

    A note says, for instance, where a failed adopt kept its worktree.
    """
    match error:
        case CancelledError():
            detail = "interrupted; run again to resume"
        case GitHubError() | PluginError():
            detail = error.detail
        case GitStepError():
            detail = str(error)
    return " ".join([detail, *getattr(error, "__notes__", [])])


def format_release_event(event: ReleaseEvent) -> str:
    """Return the progress line for one step of a release."""
    match event:
        case Pushed() | Opened() | Waiting():
            return format_event(event)
        case Tagged():
            return f"Tagged {event.plugin_tag} and {event.plain_tag}"


def format_release_outcome(outcome: ReleaseOutcome, version: str) -> str:
    """Return how the release of *version* ended, as a clause."""
    if not outcome.released:
        return format_merge_outcome(outcome.merge) if outcome.merge else ""
    said = (
        format_fast_forward(outcome.base, outcome.fast_forward)
        if outcome.fast_forward is not None
        else ""
    )
    return f"released {version}; {said}"
