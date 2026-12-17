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
    KeptWorktreeError,
    Locking,
    Outcome as AdoptOutcome,
    OutcomeKind,
    Preview as AdoptPreview,
    PreviewKind,
    Result,
    Start,
)
from iglootools.common.adopt_all import (
    RENOVATE_CONFIG,
    ProblemKind,
    ProjectProblem,
    SelectionError,
    SkipKind,
    Skipped,
)
from iglootools.common.callers import AdditionKind
from iglootools.common.pins import COMMON
from iglootools.common.plugin import PROJECT_PLUGINS, PluginError
from iglootools.common.release import (
    PLUGIN_JSON,
    Outcome as ReleaseOutcome,
    Plan as ReleasePlan,
    PlanKind,
    ReleaseEvent,
    Stage,
    Tagged,
    TagMismatchError,
    VersionFieldError,
    WrongRepositoryError,
)
from iglootools.common.sharing import Unshared, UnsharedKind
from iglootools.github.client import GitHubError
from iglootools.github.events import Branched, Opened, Pushed
from iglootools.github.local import GitStepError
from iglootools.github.merge import Waiting
from iglootools.github.output import (
    format_event,
    format_fast_forward,
    format_git_step_error,
    format_merge_outcome,
)
from iglootools.workspace.output import format_clone_failure, format_plugin_error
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
            return f"Added {format_addition(event.kind)} in {event.path}"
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


def format_release_plan(found: ReleasePlan) -> str:
    """Return where the release stands, or why it cannot go on, as a clause."""
    version, current = found.version, found.current
    match found.kind:
        case PlanKind.FULL:
            return f"releasing {version}, after {current}"
        case PlanKind.RESUME_AFTER_BUMP:
            return "resuming: the bump has merged"
        case PlanKind.RESUME_AFTER_PLUGIN_TAG:
            return f"resuming: iglootools--v{version} exists"
        case PlanKind.ALREADY_RELEASED:
            return f"{version} is already released"
        case PlanKind.INVALID_VERSION:
            return f"give the version as X.Y.Z, not {version!r}"
        case PlanKind.PLAIN_TAG_ALONE:
            return f"v{version} exists without iglootools--v{version}"
        case PlanKind.NOT_NEWER:
            return f"{version} is not newer than the current {current}"
        case PlanKind.TAG_WITHOUT_BUMP:
            return f"a {version} tag exists, but plugin.json is still {current}"


def format_release_steps(found: ReleasePlan) -> list[str]:
    """Return what a release would do for *found*, one step per line."""
    version = found.version
    said = format_release_plan(found)
    return [
        said[0].upper() + said[1:] + ".",
        *(line for stage in found.stages for line in _stage_lines(stage, version)),
        "Would fast-forward the checkout's default branch, where that is safe.",
    ]


def _stage_lines(stage: Stage, version: str) -> list[str]:
    match stage:
        case Stage.BUMP:
            return [
                (
                    f"Would create chore/release-{version} from the default branch, "
                    "up to date, in a temporary worktree."
                ),
                (
                    f"Would set {PLUGIN_JSON} to {version}, commit, push and open a "
                    "pull request."
                ),
                "Would merge it once every check has passed, then delete the branch.",
            ]
        case Stage.PLUGIN_TAG:
            return [
                (
                    "Would run `claude plugin validate .` and "
                    "`claude plugin tag --push` on the default branch, in a "
                    f"temporary worktree, creating iglootools--v{version}."
                ),
            ]
        case Stage.PLAIN_TAG:
            return [
                (
                    f"Would tag iglootools--v{version}'s commit v{version}, push it, "
                    "and check both tags name it."
                ),
            ]


def format_addition(kind: AdditionKind) -> str:
    """Return what adopting adds to a file, as a noun phrase."""
    match kind:
        case AdditionKind.PROJECT_PLUGINS:
            return ", ".join(PROJECT_PLUGINS) + " enabled"
        case AdditionKind.VSCODE_EXTENSIONS:
            return "the recommended VSCode extensions"
        case AdditionKind.MISE_TASKS:
            return "the release's mise tasks for the checks"
        case AdditionKind.TASK_REFERENCE:
            return "those tasks in the task reference"
        case AdditionKind.SUBMISSION_CALLER:
            return "the dependency graph submission's caller"
        case AdditionKind.WORKFLOW_ROW:
            return "its row in the Workflows table"
        case AdditionKind.TYPE_CHECKER:
            return "ty in pyright's place"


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
        *(["Would regenerate uv.lock."] if found.locks else []),
        (
            "Would commit what still differs, and push: "
            f"chore: move to iglootools {found.version}."
        ),
        removal,
        "Would open a pull request into the default branch.",
        *_finish_lines(found),
    ]


def _move_line(move: FileChanged | FileAdded) -> str:
    match move:
        case FileChanged():
            return (
                f"Would change {format_counts(move.pins, move.renamed)} in {move.path}"
            )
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
    """Return why adopt-common leaves a directory or project out, as a clause."""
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


def format_unshared(item: Unshared) -> str:
    """Return the line saying what keeps common's sessions from sharing the plugin."""
    match item.kind:
        case UnsharedKind.NO_PLUGIN_DIR:
            return (
                f"{item.path} does not set CLAUDE_CODE_PLUGIN_DIRS = "
                '"{{config_root}}" under [env]: sessions in common would not load the '
                "plugin from the checkout."
            )
        case UnsharedKind.RELEASED_PLUGIN:
            return (
                f"{item.path} enables {item.name}: the released copy would load beside "
                "the working tree's. Remove it."
            )
        case UnsharedKind.WIRED_HOOK:
            return (
                f"{item.path} runs hooks/{item.name}, which the plugin already runs: "
                "remove it, or it runs twice."
            )
        case UnsharedKind.SHADOWED_SKILL:
            return (
                f"{item.path} has the name of the plugin skill skills/{item.name}: "
                "rename it, or change the plugin's instead."
            )
        case UnsharedKind.SHADOWED_AGENT:
            return (
                f"{item.path} has the name of the plugin agent agents/{item.name}.md: "
                "rename it, or change the plugin's instead."
            )
