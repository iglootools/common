"""The wording of adopting a release of common, for the CLI modules to print."""

from collections.abc import Sequence

from iglootools.adoption.adopt_all import (
    RENOVATE_CONFIG,
    ProblemKind,
    ProjectProblem,
    SelectionError,
    SkipKind,
    Skipped,
)
from iglootools.adoption.callers import AdditionKind
from iglootools.adoption.events import (
    AdoptEvent,
    ConfigMoved,
    FastForwarded,
    FileAdded,
    FileChanged,
    FileFixed,
    Finishing,
    FinishingFailed,
    Locking,
)
from iglootools.adoption.outcome import (
    KeptWorktreeError,
    Outcome as AdoptOutcome,
    OutcomeKind,
    Result,
)
from iglootools.adoption.preview import Preview as AdoptPreview, PreviewKind
from iglootools.checkouts.output import format_clone_failure
from iglootools.foundation.kebab import kebab
from iglootools.foundation.parallel import CancelledError
from iglootools.pins.commonreleases import COMMON
from iglootools.project.locks import FILES
from iglootools.pullrequests.events import Branched, Opened, Pushed
from iglootools.pullrequests.output import format_event, format_merge_outcome
from iglootools.pullrequests.watch import Waiting
from iglootools.services.github.client import GitHubError
from iglootools.standards.setup.findings import SetupRule
from iglootools.tools.claude.output import format_plugin_error
from iglootools.tools.claude.plugin import PluginError
from iglootools.tools.git.local import GitStepError
from iglootools.tools.git.output import format_fast_forward, format_git_step_error
from iglootools.tools.git.worktree import Start


def format_counts(pins: int, renamed: int) -> str:
    """Return what changed in a file: "1 pin(s)", "2 old name(s)", or both."""
    return " and ".join(
        [
            *([f"{pins} pin(s)"] if pins else []),
            *([f"{renamed} old name(s)"] if renamed else []),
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
            return f"Added {format_addition(event.kind)} in {event.path}"
        case FileFixed():
            return f"Corrected {format_rules(event.rules)} in {event.path}"
        case ConfigMoved():
            return f"Moved {event.old} to {event.path}"
        case Locking():
            return f"Updating {FILES[event.lock].written[0]}"
        case Finishing():
            return f"Running iglootools repo checks {event.family}"
        case FinishingFailed():
            return (
                f"iglootools repo checks {event.family} failed, going on without it:"
                f" {event.said}"
            )
        case FastForwarded():
            said = format_fast_forward(event.base, event.result)
            return said[0].upper() + said[1:]


def format_rules(fixed: Sequence[SetupRule]) -> str:
    """Return the setup rules a file was corrected for, or what they led to."""
    return ", ".join(map(kebab, fixed)) or "what the other corrections need"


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
    error: GitHubError
    | GitStepError
    | CancelledError
    | PluginError
    | KeptWorktreeError,
) -> str:
    """Return what stopped an adopt, and where it kept its worktree, if it did."""
    match error:
        case CancelledError():
            return "interrupted; run again to resume"
        case GitHubError():
            return error.detail
        case PluginError():
            return format_plugin_error(error)
        case GitStepError():
            return format_git_step_error(error)
        case KeptWorktreeError():
            failure = format_adopt_failure(error.error)
            return f"{failure} The worktree is kept at {error.path}."


def format_addition(kind: AdditionKind) -> str:
    """Return what adopting adds to a file, as a noun phrase."""
    match kind:
        case AdditionKind.MISE_TASKS:
            return "the release's mise tasks for the checks"
        case AdditionKind.TASK_REFERENCE:
            return "those tasks in the task reference"
        case AdditionKind.GENERATED_WORKFLOW:
            return "the workflow the release generates"
        case AdditionKind.WORKFLOW_ROW:
            return "its row in the Workflows table"


def format_adopt_preview(found: AdoptPreview) -> list[str]:
    """Return what an adopt would do, from *found*, one step per line."""
    plugin = (
        ["Would update the Claude Code plugin installed for the project."]
        if found.update_plugin
        else []
    )
    match found.kind:
        case PreviewKind.ALREADY_MERGED:
            return [f"Already merged in #{found.pull_number}: nothing to do.", *plugin]
        case PreviewKind.CLOSED_UNMERGED:
            return [f"Would refuse: #{found.pull_number} was closed without merging."]
        case PreviewKind.RESUME:
            return [f"Would resume #{found.pull_number}.", *_finish_lines(found)]
        case PreviewKind.NEWER_PIN:
            return [f"Would refuse: the project already pins the newer {found.newer}."]
        case PreviewKind.ALREADY_ON_RELEASE:
            return [
                f"Already on iglootools {found.version}: nothing to do.",
                *plugin,
            ]
        case PreviewKind.CHANGE:
            return _change_lines(found)


def _change_lines(found: AdoptPreview) -> list[str]:
    branch = found.branch
    match found.start:
        case Start.NEW:
            opening = f"Would create {branch} from the default branch, up to date"
        case Start.LOCAL:
            opening = f"Would continue on the local {branch} an earlier run left"
        case Start.REMOTE:
            opening = (
                f"Would continue from {branch} on GitHub, which an earlier run pushed"
            )
    removal = "Would remove the worktree" + (
        ", or keep it if a step fails." if found.workplace.keep_worktree else "."
    )
    return [
        opening + ", in a temporary worktree.",
        *(_move_line(move) for move in found.moves),
        *(f"Would regenerate {FILES[lock].written[0]}." for lock in found.locks),
        *(f"Would run iglootools repo checks {family}." for family in found.finishing),
        (
            "Would commit what still differs, and push: "
            f"chore: move to iglootools {found.version}."
        ),
        removal,
        "Would open a pull request into the default branch.",
        *_finish_lines(found),
    ]


def _move_line(move: FileChanged | FileFixed | ConfigMoved | FileAdded) -> str:
    match move:
        case FileChanged():
            return (
                f"Would change {format_counts(move.pins, move.renamed)} in {move.path}"
            )
        case FileFixed():
            return f"Would correct {format_rules(move.rules)} in {move.path}"
        case ConfigMoved():
            return f"Would move {move.old} to {move.path}"
        case FileAdded():
            return f"Would add {format_addition(move.kind)} in {move.path}"


def _finish_lines(found: AdoptPreview) -> list[str]:
    if not found.merge_it:
        return ["Would stop there (--no-merge)."]
    return [
        "Would merge it once every check has passed, then delete the branch.",
        *(
            []
            if found.workplace.skip_fast_forward
            else [
                "Would fast-forward the checkout's default branch, where that is safe.",
            ]
        ),
        *(
            ["Would update the Claude Code plugin installed for the project."]
            if found.update_plugin
            else []
        ),
    ]


def format_skipped(item: Skipped) -> str:
    """Return why `pins adopt` leaves a directory or project out, as a clause."""
    match item.kind:
        case SkipKind.ARCHIVED:
            return "archived"
        case SkipKind.OTHER_ORIGIN:
            return format_clone_failure(item.failure) if item.failure else ""
        case SkipKind.PINS_NOTHING:
            return "pins nothing on common"
        case SkipKind.EXCLUDED:
            return "excluded"
        case SkipKind.NOT_SELECTED:
            return "not in --only"
        case SkipKind.NOT_CHECKED_OUT:
            return (
                f"not checked out, and its {RENOVATE_CONFIG} does not extend "
                f"{COMMON.slug}"
            )


def format_project_problem(problem: ProjectProblem) -> str:
    """Return what stops a project from being adopted, and how to fix it."""
    match problem.kind:
        case ProblemKind.ORIGIN_UNREACHABLE:
            first = (problem.stderr.splitlines() or ["no reason given"])[0]
            return (
                f"cannot reach origin without a prompt ({first}); load your key with "
                "`ssh-add`, or log in to git over HTTPS"
            )


def format_selection_error(error: SelectionError) -> str:
    """Return which projects --only or --exclude named that the workspace lacks."""
    return f"no such project in the workspace: {', '.join(error.unknown)}"
