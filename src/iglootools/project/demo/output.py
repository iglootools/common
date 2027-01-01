"""Word what publishing the demo did, or why it stopped, for the CLI modules."""

from iglootools.project.demo.publish import (
    Awaiting,
    Dispatched,
    PlanKind,
    PublishEvent,
    PublishPlan,
    PublishResult,
    Uploaded,
)
from iglootools.project.demo.upload import DemoError, DemoErrorKind
from iglootools.projectfacts.metadata import DemoSettings
from iglootools.pullrequests.events import Opened, Pushed
from iglootools.pullrequests.output import format_event, format_merge_outcome
from iglootools.pullrequests.watch import Waiting
from iglootools.tools.git.output import format_fast_forward


def format_demo_error(error: DemoError, settings: DemoSettings) -> str:
    """Return what stopped publishing the demo, and how to go on."""
    command = " ".join(error.command)
    match error.kind:
        case DemoErrorKind.TOOL_MISSING:
            return (
                f"{error.command[0]} not found. Install it, usually through mise.toml."
            )
        case DemoErrorKind.COMMAND_FAILED:
            return f"{command} failed:\n{error.stderr}"
        case DemoErrorKind.NO_SUCCESSFUL_RUN:
            return (
                f"No successful run of {settings.workflow} found. Trigger one with "
                f"`gh workflow run {settings.workflow}`, or record locally and upload "
                "with `asciinema upload`."
            )
        case DemoErrorKind.NO_CAST_IN_ARTIFACT:
            return (
                f"No {settings.cast} in the {settings.artifact} artifact of run "
                f"{error.run_id}."
            )
        case DemoErrorKind.UPLOAD_FAILED:
            return (
                f"asciinema upload failed:\n{error.stderr}\n"
                "If it timed out, check that this machine can reach asciinema.org: "
                "GitHub-hosted runners cannot, which is why this command exists."
            )
        case DemoErrorKind.NO_RECORDING_URL:
            return (
                "The upload succeeded, but asciinema's output holds no recording URL:\n"
                f"{error.stderr}\nPoint {settings.readme.name}'s embed at it by hand."
            )
        case DemoErrorKind.NO_RELEASE:
            return "The repository has no release on GitHub to publish a demo of."
        case DemoErrorKind.NO_EMBED:
            return (
                f"No asciicast embed in the default branch's {settings.readme.name}, "
                "so nothing was uploaded. Add a line like\n"
                "  [![asciicast](https://asciinema.org/a/<id>.svg)]"
                "(https://asciinema.org/a/<id>)"
            )
        case DemoErrorKind.SERVER_UNREACHABLE:
            return (
                "Cannot tell which release the published recording shows, so nothing "
                f"was uploaded: {error.stderr}"
            )
        case DemoErrorKind.RUN_NOT_NAMED:
            return (
                f"Started {settings.workflow}, but GitHub did not say which run it is. "
                "Run this again in a minute: it waits for the run."
            )
        case DemoErrorKind.RUN_FAILED:
            return (
                f"Run {error.run_id} of {settings.workflow} recorded no demo. "
                f"Run 'gh run view {error.run_id} --log-failed' to see why."
            )
        case DemoErrorKind.RUN_TIMED_OUT:
            return (
                f"Run {error.run_id} of {settings.workflow} has not finished. "
                "Run this again to go on waiting for it."
            )
        case DemoErrorKind.OTHER_RECORDING:
            return (
                f"Run {error.run_id} recorded {error.title or 'an untitled demo'}, not "
                "the latest release's, so nothing was uploaded."
            )


def format_publish_event(event: PublishEvent) -> str:
    """Return the progress line for one step of publishing the demo."""
    match event:
        case Awaiting():
            return f"Waiting for run {event.run_id}, which may be recording the demo"
        case Dispatched():
            return f"Recording the demo of {event.tag} in run {event.run_id}"
        case Uploaded():
            return f"Uploaded {event.url}"
        case Pushed() | Opened() | Waiting():
            return format_event(event)


def format_publish_preview(plan: PublishPlan, *, merge_it: bool) -> list[str]:
    """Return what publishing would do, one step per line."""
    tag = plan.release.tag
    finish = (
        "Would merge it once every check has passed, then delete the branch."
        if merge_it
        else "Would stop there (--no-merge)."
    )
    proposing = ["Would open a pull request into the default branch.", finish]
    uploading = [
        "Would upload it to asciinema.org.",
        f"Would point the README at it on {plan.branch}, in a temporary worktree.",
        *proposing,
    ]
    match plan.kind:
        case PlanKind.ALREADY_SHOWN | PlanKind.ALREADY_MERGED:
            return [f"{format_done(plan)}: nothing to do."]
        case PlanKind.CLOSED_UNMERGED:
            return [f"Would refuse: {format_closed(plan)}."]
        case PlanKind.RESUME:
            return [f"Would resume #{plan.pull_number}.", finish]
        case PlanKind.FINISH_BRANCH:
            return [
                f"Would push {plan.branch}, which an earlier run left.",
                *proposing,
            ]
        case PlanKind.UPLOAD:
            return [f"Would take run {plan.run_id}'s recording of {tag}.", *uploading]
        case PlanKind.WAIT:
            return [
                f"Would wait for run {plan.run_id}, and record {tag} if it did not.",
                *uploading,
            ]
        case PlanKind.RECORD:
            return [f"Would run the demo workflow to record {tag}.", *uploading]


def format_done(plan: PublishPlan) -> str:
    """Return why the release's demo needs no publishing, as a clause."""
    merged = f", merged in #{plan.pull_number}" if plan.pull_number is not None else ""
    return f"the demo of {plan.release.tag} is already published{merged}"


def format_closed(plan: PublishPlan) -> str:
    """Return why a pull request closed on purpose stops publishing, as a clause."""
    return (
        f"#{plan.pull_number} was closed without merging; reopen it to publish the "
        f"demo of {plan.release.tag}"
    )


def format_publish_result(result: PublishResult) -> str:
    """Return how publishing ended, as a clause."""
    plan = result.plan
    match plan.kind:
        case PlanKind.ALREADY_SHOWN | PlanKind.ALREADY_MERGED:
            return format_done(plan)
        case PlanKind.CLOSED_UNMERGED:
            return format_closed(plan)
        case _ if result.landed is None:
            return "opened, not merged (--no-merge)"
        case _:
            merged = format_merge_outcome(result.landed.merge)
            if result.landed.fast_forward is None:
                return merged
            forwarded = format_fast_forward(plan.base, result.landed.fast_forward)
            return f"{merged}; {forwarded}"
