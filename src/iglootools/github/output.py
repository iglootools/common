"""
The wording of the github group's results, for the CLI modules to print.

Only CLI code imports this module: the core returns kinds and fields, and these
functions turn them into the unindented text a user reads.
"""

import tomllib

from iglootools.git.local import GitStepError, GitStepFailureKind
from iglootools.git.worktree import FastForward, FastForwardAction
from iglootools.github.client import GitHubError
from iglootools.github.events import Branched, Opened, Pushed
from iglootools.github.merge import (
    Action,
    Outcome,
    OutcomeKind,
    Preview,
    Verdict,
    VerdictKind,
    Waiting,
)
from iglootools.github.prune import (
    Decision,
    DecisionReason,
    LocalKeep,
    LocalKeepKind,
    Pruned,
    WorktreeDecision,
    WorktreePrune,
    WorktreeReason,
)
from iglootools.github.settings import ReadError
from iglootools.github.ship import RebaseError, Refusal, RefusalKind, ShipPlan
from iglootools.project import ProjectError, ProjectErrorKind


def format_read_error(error: ReadError) -> str:
    """Return why a repository's settings, or the organization's, could not be read."""
    match error:
        case GitHubError():
            return error.detail
        case ProjectError():
            return _format_project_error(error)
        case tomllib.TOMLDecodeError():
            return f"pyproject.toml is not valid TOML: {error}"


def _format_project_error(error: ProjectError) -> str:
    match error.kind:
        case ProjectErrorKind.NO_PYPROJECT:
            return f"{error.path} not found"
        case ProjectErrorKind.NO_PROJECT_NAME:
            return f"{error.path} has no [project] name"
        case ProjectErrorKind.INVALID_SETTING:
            return (
                f"{error.path}: {error.setting} in [tool.iglootools] has a wrong type"
                " or value"
            )
        case ProjectErrorKind.UNKNOWN_SETTING:
            return f"{error.path}: [tool.iglootools] has no setting {error.setting}"


def format_git_step_error(error: GitStepError) -> str:
    """Return what a failed git step did, or why it stopped."""
    match error.kind:
        case GitStepFailureKind.COMMAND_FAILED:
            return f"{' '.join(error.command)}: {error.output}"
        case GitStepFailureKind.SWITCHED_BRANCH:
            return (
                f"the checkout left {error.branch} for"
                f" {error.current or 'a detached HEAD'} before the commit, so nothing"
                " was committed or pushed; the changes meant for"
                f" {error.branch} are uncommitted there"
            )


def format_decision_reason(decision: Decision) -> str:
    """Return, in a few words, why prune deletes a branch or keeps it."""
    branch, default_branch = decision.branch, decision.default_branch
    match decision.reason:
        case DecisionReason.DEFAULT_BRANCH:
            return "default branch"
        case DecisionReason.PROTECTED:
            return "protected"
        case DecisionReason.PUSHED_AFTER_MERGE:
            return f"{branch.ahead} commit(s) pushed after #{branch.pull_number} merged"
        case DecisionReason.MERGED:
            return f"#{branch.pull_number} merged"
        case DecisionReason.OPEN:
            return f"#{branch.pull_number} open"
        case DecisionReason.CLOSED:
            return f"#{branch.pull_number} closed without merging"
        case DecisionReason.UNMERGED_AGENT_WORK:
            return f"{branch.local_ahead} commit(s) {default_branch} lacks"
        case DecisionReason.MERGED_AGENT_WORK:
            return f"Claude Code's, nothing {default_branch} lacks"
        case DecisionReason.NO_PULL:
            return "no pull request"


def format_worktree_reason(decision: WorktreeDecision) -> str:
    """Return, in a few words, why prune removes an agent's worktree or keeps it."""
    match decision.reason:
        case WorktreeReason.LOCKED:
            return "locked, so an agent may still be using it"
        case WorktreeReason.UNCOMMITTED:
            return "uncommitted changes"
        case WorktreeReason.UNMERGED:
            return (
                f"{decision.worktree.ahead} commit(s) {decision.default_branch} lacks"
            )
        case WorktreeReason.MERGED:
            return f"nothing {decision.default_branch} lacks"


def format_pruned_done(pruned: Pruned, *, dry_run: bool) -> list[str]:
    """Return what deleting a merged branch did, or would do, where and why."""
    name = pruned.decision.branch.name
    verb = "would delete" if dry_run else "deleted"
    reason = format_decision_reason(pruned.decision)
    return [
        *([f"{verb} {name} on GitHub ({reason})"] if pruned.remote else []),
        *([f"{verb} the local {name} ({reason})"] if pruned.local else []),
    ]


def format_pruned_problems(pruned: Pruned) -> list[str]:
    """Return why deleting a merged branch kept its local copy, if it did."""
    name = pruned.decision.branch.name
    return (
        []
        if pruned.kept is None
        else [f"kept the local {name}: {_format_local_keep(pruned.kept)}"]
    )


def _format_local_keep(kept: LocalKeep) -> str:
    match kept.kind:
        case LocalKeepKind.CHECKED_OUT:
            return "it is checked out"
        case LocalKeepKind.REFUSED:
            return kept.stderr


def format_worktree_prune_done(pruned: WorktreePrune, *, dry_run: bool) -> list[str]:
    """Return the agents' worktrees pruning removed, or would remove, and why."""
    verb = "would remove" if dry_run else "removed"
    return [
        f"{verb} the worktree {decision.worktree.path}"
        f" ({format_worktree_reason(decision)})"
        for decision in pruned.removed
    ]


def format_worktree_prune_problems(pruned: WorktreePrune) -> list[str]:
    """Return the agents' worktrees git refused to remove, with what it said."""
    return [
        f"kept the worktree {failure.path}: {failure.stderr}"
        for failure in pruned.failures
    ]


def format_verdict(verdict: Verdict) -> str:
    """Return why merge-when-green takes its next action, as a clause."""
    checks = ", ".join(verdict.checks)
    match verdict.kind:
        case VerdictKind.ALREADY_MERGED:
            return "already merged"
        case VerdictKind.CLOSED:
            return "closed without being merged"
        case VerdictKind.DRAFT:
            return "still a draft"
        case VerdictKind.STALE_HEAD:
            return f"waiting for GitHub to report the pushed head {verdict.head[:7]}"
        case VerdictKind.CHECKS_FAILED:
            return f"failed: {checks}"
        case VerdictKind.CHECKS_NOT_STARTED:
            return f"waiting for {checks} to start"
        case VerdictKind.CHECKS_PENDING:
            return f"waiting for {checks}"
        case VerdictKind.NO_CHECKS_YET:
            return "waiting for checks to start"
        case VerdictKind.CHECKS_PASSED:
            return "every check passed"
        case VerdictKind.MERGEABILITY_UNKNOWN:
            return "waiting for GitHub to compute mergeability"
        case VerdictKind.CLEARING_BLOCK:
            return "waiting for GitHub to clear the merge block"
        case VerdictKind.BLOCKED:
            return "blocked by a rule other than the checks"
        case VerdictKind.BEHIND:
            return f"behind {verdict.base_ref}: update the branch"
        case VerdictKind.CONFLICTS:
            return f"conflicts with {verdict.base_ref}"
        case VerdictKind.NOT_MERGEABLE:
            return f"not mergeable ({verdict.mergeable_state})"


def format_merge_outcome(outcome: Outcome) -> str:
    """Return how merge-when-green ended, as a clause."""
    match outcome.kind:
        case OutcomeKind.MERGED:
            return "merged"
        case OutcomeKind.ALREADY_MERGED:
            return "already merged"
        case OutcomeKind.REFUSED:
            return _last_verdict(outcome)
        case OutcomeKind.NOT_REPORTED_MERGED:
            return "GitHub did not report it merged"
        case OutcomeKind.TIMED_OUT:
            return f"timed out, {_last_verdict(outcome)}"


def _last_verdict(outcome: Outcome) -> str:
    return format_verdict(outcome.verdict) if outcome.verdict else ""


def format_merge_preview(found: Preview) -> list[str]:
    """Return what merge-when-green would do, from *found*, one action per line."""
    pull, verdict = found.pull, found.verdict
    cleanup = (
        [f"Would delete {pull.head_ref} on GitHub, and locally if checked out."]
        if found.deletes_branch
        else []
    )
    merge_line = (
        f"merge #{pull.number} (head {pull.head_sha[:7]}) into {pull.base_ref} "
        "with a merge commit."
    )
    match verdict.action:
        case Action.DONE:
            return ["Already merged.", *cleanup]
        case Action.REFUSE:
            return [f"Would not merge: {format_verdict(verdict)}."]
        case Action.WAIT:
            return [
                f"Would wait: {format_verdict(verdict)}.",
                f"Then, if every check passes: would {merge_line}",
                *cleanup,
            ]
        case Action.MERGE:
            return [f"Would {merge_line}", *cleanup]


def format_fast_forward(base: str, result: FastForward | GitStepError) -> str:
    """Return what fast-forwarding *base* after a merge did, as a clause."""
    if isinstance(result, GitStepError):
        return f"{base} not fast-forwarded: {format_git_step_error(result)}"
    match result.action:
        case FastForwardAction.UP_TO_DATE:
            return f"{base} already up to date"
        case FastForwardAction.MOVE_REF | FastForwardAction.MERGE:
            return f"fast-forwarded {base}"
        case FastForwardAction.DIVERGED:
            return f"{base} left alone: it has commits GitHub lacks"
        case FastForwardAction.HAS_CHANGES:
            return f"{base} left alone: {result.checkout} has changes"


def format_event(event: Branched | Pushed | Opened | Waiting) -> str:
    """Return the progress line for one of the shared events, or merge's waiting."""
    match event:
        case Branched():
            return f"On {event.branch}"
        case Pushed():
            return f"Pushed {event.branch}"
        case Opened(resumed=True):
            return f"Resuming {event.repository.slug}#{event.pull}"
        case Opened():
            return f"Opened {event.repository.slug}#{event.pull}"
        case Waiting():
            return format_verdict(event.verdict)


def format_ship_refusal(refusal: Refusal) -> str:
    """Return why the commits checked out do not ship, and what to do about it."""
    match refusal.kind:
        case RefusalKind.NOTHING_TO_SHIP:
            return f"Nothing to ship: origin/{refusal.base} has every commit."
        case RefusalKind.DETACHED:
            return "No branch is checked out: switch to the one to ship."
        case RefusalKind.UNCOMMITTED:
            return "The checkout has uncommitted changes: commit or stash them first."
        case RefusalKind.BRANCH_NEEDED:
            return (
                "The commit's subject gives no branch name, as it is no Conventional"
                " Commit: name the branch with --branch."
            )
        case RefusalKind.BRANCH_TAKEN:
            return (
                f"The branch {refusal.expected} exists already, here or on GitHub: name"
                " another with --branch, or delete it if its work is no longer needed."
            )
        case RefusalKind.BRANCH_UNCONFIRMED:
            instead = "" if refusal.expected is None else f", not {refusal.expected}"
            return (
                f"{refusal.branch} is checked out{instead}: to ship the"
                f" {refusal.commits} commit(s) it has over {refusal.base}, pass"
                f" --branch {refusal.branch}."
            )
        case RefusalKind.BRANCH_NOT_APPLICABLE:
            return (
                f"--branch names a branch for commits made on {refusal.base}: these are"
                f" on {refusal.branch} already."
            )
        case RefusalKind.TITLE_NEEDED:
            return (
                f"{refusal.commits} commits to ship: give the pull request's title"
                " with --title."
            )


def format_ship_preview(plan: ShipPlan, *, merge_it: bool) -> list[str]:
    """Return what shipping *plan* would do, one action per line."""
    return [
        *(
            [f"Would move {len(plan.commits)} commit(s) to a new {plan.branch}."]
            if plan.creates_branch
            else []
        ),
        f"Would rebase {plan.branch} onto origin/{plan.base}, and push it.",
        f"Would open a pull request, unless one is open: {plan.title}",
        *(["Would merge it once every check passes."] if merge_it else []),
    ]


def format_rebase_error(error: RebaseError) -> str:
    """Return what stopped the rebase, and how to go on."""
    return (
        f"{error.branch} does not rebase onto origin/{error.base}, and was left as it"
        f" was:\n{error.output}\nRun 'git rebase origin/{error.base}', resolve the"
        " conflicts, then run 'iglootools repo ship' again."
    )
