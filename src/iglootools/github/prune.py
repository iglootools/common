"""
Delete the branches whose pull request has merged, on GitHub and locally.

A branch is deleted only when its latest pull request is merged and the default branch
holds every commit it has: one pushed to again after the merge, as Renovate does when it
reuses a branch name, carries work nobody merged. Everything else is kept, each for a
reason the plan states: the default branch, a protected branch, a
branch with an open pull request, one whose latest pull request was closed without
merging (it may hold work nobody merged), and one with no pull request at all, such as
`gh-pages`.

Claude Code leaves worktrees behind too: each agent run with worktree isolation gets one
under `.claude/worktrees/`, on a `worktree-<name>` branch that never reaches GitHub, and
Claude Code removes it only when the agent changed nothing. Such a worktree is removed,
and such a branch deleted, once origin's default branch holds every commit it has and
nothing in it is uncommitted.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from urllib.parse import quote

from iglootools.github import local
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.process import Run, capture

CLAUDE_WORKTREES = Path(".claude", "worktrees")
"""Where Claude Code puts the worktrees it creates, under the main checkout."""

CLAUDE_BRANCH_PREFIX = "worktree-"
"""Claude Code names the branch of such a worktree after it: worktree-<directory>."""


class PullState(StrEnum):
    """The state of a branch's latest pull request, NONE when it has none."""

    NONE = "none"
    OPEN = "open"
    MERGED = "merged"
    CLOSED = "closed"


@dataclass(frozen=True)
class Branch:
    """A branch on GitHub or in the checkout, and its latest pull request."""

    name: str
    on_remote: bool
    local: bool
    protected: bool
    pull: PullState
    pull_number: int | None = None
    ahead: int = 0
    """Commits the branch on GitHub has that the default branch lacks; 0 if unknown."""
    local_ahead: int = 0
    """
    Commits the local branch has that origin's default branch lacks.

    Counted only for a Claude Code branch (count_local_work); 0 otherwise.
    """

    @property
    def is_claude_code(self) -> bool:
        """Tell whether Claude Code made this local-only branch for a worktree."""
        return (
            self.name.startswith(CLAUDE_BRANCH_PREFIX)
            and self.local
            and not self.on_remote
            and self.pull is PullState.NONE
        )

    @property
    def where(self) -> str:
        """Say where the branch is: locally, on GitHub, or both."""
        return " and ".join(
            [
                *(["local"] if self.local else []),
                *(["GitHub"] if self.on_remote else []),
            ],
        )


class DecisionReason(StrEnum):
    """Why prune deletes a branch, or keeps it."""

    DEFAULT_BRANCH = "default-branch"
    PROTECTED = "protected"
    PUSHED_AFTER_MERGE = "pushed-after-merge"
    MERGED = "merged"
    OPEN = "open"
    CLOSED = "closed"
    UNMERGED_AGENT_WORK = "unmerged-agent-work"
    MERGED_AGENT_WORK = "merged-agent-work"
    NO_PULL = "no-pull"


@dataclass(frozen=True)
class Decision:
    """
    Whether prune deletes a branch, and why.

    The reason's fields are the branch's own (its pull request, the commits it is
    ahead) and *default_branch*, which those commits are counted against.
    """

    branch: Branch
    delete: bool
    reason: DecisionReason
    default_branch: str


def decide(branch: Branch, default_branch: str) -> Decision:
    """Decide whether to delete *branch*, and why."""
    match branch:
        case Branch(name=name) if name == default_branch:
            delete, reason = False, DecisionReason.DEFAULT_BRANCH
        case Branch(protected=True):
            delete, reason = False, DecisionReason.PROTECTED
        case Branch(pull=PullState.MERGED, ahead=ahead) if ahead:
            delete, reason = False, DecisionReason.PUSHED_AFTER_MERGE
        case Branch(pull=PullState.MERGED):
            delete, reason = True, DecisionReason.MERGED
        case Branch(pull=PullState.OPEN):
            delete, reason = False, DecisionReason.OPEN
        case Branch(pull=PullState.CLOSED):
            delete, reason = False, DecisionReason.CLOSED
        case Branch(is_claude_code=True, local_ahead=ahead) if ahead:
            delete, reason = False, DecisionReason.UNMERGED_AGENT_WORK
        case Branch(is_claude_code=True):
            delete, reason = True, DecisionReason.MERGED_AGENT_WORK
        case _:
            delete, reason = False, DecisionReason.NO_PULL
    return Decision(branch, delete=delete, reason=reason, default_branch=default_branch)


def plan(branches: Sequence[Branch], default_branch: str) -> list[Decision]:
    """Decide for each of *branches*, sorted by name."""
    return [decide(branch, default_branch) for branch in sorted(branches, key=_name)]


def _name(branch: Branch) -> str:
    return branch.name


def latest_pull(
    github: GitHub,
    repository: Repository,
    branch: str,
) -> tuple[PullState, int | None]:
    """Return the state of the most recent pull request whose head is *branch*."""
    pulls = github.get(
        f"/repos/{repository.slug}/pulls?state=all&head={repository.owner}:{branch}"
        "&sort=created&direction=desc&per_page=1",
    )
    if not pulls:
        return PullState.NONE, None
    latest = pulls[0]
    if latest.get("merged_at"):
        return PullState.MERGED, int(latest["number"])
    state = PullState.OPEN if latest["state"] == "open" else PullState.CLOSED
    return state, int(latest["number"])


def gather(
    github: GitHub,
    repository: Repository,
    local_branches: Sequence[str],
) -> tuple[str, list[Branch]]:
    """
    Return the default branch, and every other branch on GitHub or in the checkout.

    Each branch comes with its latest pull request's state.
    """
    default_branch = str(github.get(f"/repos/{repository.slug}")["default_branch"])
    remote = {
        item["name"]: bool(item.get("protected"))
        for item in github.get_all(f"/repos/{repository.slug}/branches")
    }
    names = sorted(set(remote) | set(local_branches))
    return default_branch, [
        Branch(
            name=name,
            on_remote=name in remote,
            local=name in local_branches,
            protected=remote.get(name, False),
            pull=state,
            pull_number=number,
            ahead=ahead_of(github, repository, default_branch, name)
            if state == PullState.MERGED and name in remote
            else 0,
        )
        for name in names
        if name != default_branch
        for state, number in [latest_pull(github, repository, name)]
    ]


def ahead_of(
    github: GitHub,
    repository: Repository,
    default_branch: str,
    branch: str,
) -> int:
    """Return how many commits *branch* on GitHub has that *default_branch* lacks."""
    compared = github.get(
        f"/repos/{repository.slug}/compare/"
        f"{quote(default_branch, safe='/')}...{quote(branch, safe='/')}",
    )
    return int(compared["ahead_by"])


def delete_remote(github: GitHub, repository: Repository, branch: str) -> None:
    """Delete *branch* on GitHub; one already gone is not an error."""
    try:
        github.request("DELETE", f"/repos/{repository.slug}/git/refs/heads/{branch}")
    except GitHubError as error:
        if error.status not in (404, 422):
            raise


class LocalKeepKind(StrEnum):
    """Why the local copy of a branch prune deletes was kept."""

    CHECKED_OUT = "checked-out"
    REFUSED = "refused"


@dataclass(frozen=True)
class LocalKeep:
    """Why a local branch was kept: checked out, or refused by git with *stderr*."""

    kind: LocalKeepKind
    stderr: str = ""


@dataclass(frozen=True)
class Deletion:
    """
    Deleting one merged branch: a step of the plan.

    *remote* and *local* say whether the branch goes on GitHub and in the checkout;
    *kept* why the local copy stays, when the plan keeps it: it is checked out.
    """

    decision: Decision
    remote: bool
    local: bool
    kept: LocalKeep | None = None


@dataclass(frozen=True)
class Pruned:
    """
    What came of a *deletion*, or would: the step as planned, and git's refusal.

    *refused* is the standard error of a `git branch -d` that kept the local copy,
    holding commits the default branch lacks; None when git deleted it, or was not
    asked to.
    """

    deletion: Deletion
    refused: str | None = None

    @property
    def decision(self) -> Decision:
        """The decision that chose the branch."""
        return self.deletion.decision

    @property
    def remote(self) -> bool:
        """Whether the branch went, or would go, on GitHub."""
        return self.deletion.remote

    @property
    def local(self) -> bool:
        """Whether the local branch went, or would go."""
        return self.deletion.local and self.refused is None

    @property
    def kept(self) -> LocalKeep | None:
        """Why the local copy stays, when it does: as planned, or refused by git."""
        return (
            self.deletion.kept
            if self.refused is None
            else LocalKeep(LocalKeepKind.REFUSED, self.refused)
        )


def plan_deletion(decision: Decision, *, current: str) -> Deletion:
    """
    Decide where to delete the branch *decision* chose, from a checkout on *current*.

    The branch the checkout is on is kept locally, and deleted on GitHub all the same.
    """
    branch = decision.branch
    if not branch.local:
        return Deletion(decision, remote=branch.on_remote, local=False)
    if branch.name == current:
        return Deletion(
            decision,
            remote=branch.on_remote,
            local=False,
            kept=LocalKeep(LocalKeepKind.CHECKED_OUT),
        )
    return Deletion(decision, remote=branch.on_remote, local=True)


def delete_merged(
    github: GitHub,
    repository: Repository,
    planned: Deletion,
    root: Path,
    *,
    run: Run = capture,
) -> Pruned:
    """
    Delete the branch as *planned*, on GitHub and in the checkout at *root*.

    Returns the outcome of *planned*: a local branch `git branch -d` refuses, holding
    commits the default branch lacks, is kept, and the outcome holds git's refusal.
    Raises GitHubError when GitHub refuses.

    A Claude Code branch is deleted with `-D`: it has no upstream, so `-d` would weigh
    it against whatever the checkout is on, and decide already found each of its commits
    in origin's default branch. Git still refuses one a worktree has checked out.
    """
    branch = planned.decision.branch
    if planned.remote:
        delete_remote(github, repository, branch.name)
    if not planned.local:
        return Pruned(planned)
    delete = "-D" if branch.is_claude_code else "-d"
    result = run(["git", "branch", "-q", delete, branch.name], root)
    return Pruned(
        planned,
        refused=result.stderr.strip() if result.returncode != 0 else None,
    )


def count_local_work(
    root: Path,
    default_branch: str,
    branches: Sequence[Branch],
    *,
    run: Run = capture,
) -> list[Branch]:
    """
    Return *branches*, each Claude Code one with the commits origin's default lacks.

    Counts against the remote-tracking branch as it stands in the checkout at *root*:
    a stale one counts more, and keeps more. Raises GitStepError when git cannot count.
    """
    return [
        replace(
            branch,
            local_ahead=_count_ahead(
                root,
                default_branch,
                f"refs/heads/{branch.name}",
                run=run,
            ),
        )
        if branch.is_claude_code
        else branch
        for branch in branches
    ]


def _count_ahead(root: Path, default_branch: str, commit: str, *, run: Run) -> int:
    since = f"refs/remotes/origin/{default_branch}"
    return int(local.git(root, "rev-list", "--count", f"{since}..{commit}", run=run))


@dataclass(frozen=True)
class AgentWorktree:
    """
    A worktree Claude Code made under .claude/worktrees/, and what it holds.

    *path* is relative to the main checkout, and *branch* empty for a detached HEAD.
    """

    path: Path
    branch: str
    locked: bool
    changed: bool
    """Whether it has uncommitted changes or untracked files."""
    ahead: int
    """Commits its HEAD has that origin's default branch lacks."""


class WorktreeReason(StrEnum):
    """Why prune removes an agent's worktree, or keeps it."""

    LOCKED = "locked"
    UNCOMMITTED = "uncommitted"
    UNMERGED = "unmerged"
    MERGED = "merged"


@dataclass(frozen=True)
class WorktreeDecision:
    """
    Whether prune removes an agent's worktree, and why.

    The reason's fields are the worktree's own (the commits it is ahead) and
    *default_branch*, which those commits are counted against.
    """

    worktree: AgentWorktree
    remove: bool
    reason: WorktreeReason
    default_branch: str


def decide_worktree(worktree: AgentWorktree, default_branch: str) -> WorktreeDecision:
    """
    Decide whether to remove *worktree*, and why.

    Claude Code locks an agent's worktree while the agent runs, so a locked one is
    kept: the agent may still be working in it.
    """
    match worktree:
        case AgentWorktree(locked=True):
            remove, reason = False, WorktreeReason.LOCKED
        case AgentWorktree(changed=True):
            remove, reason = False, WorktreeReason.UNCOMMITTED
        case AgentWorktree(ahead=ahead) if ahead:
            remove, reason = False, WorktreeReason.UNMERGED
        case _:
            remove, reason = True, WorktreeReason.MERGED
    return WorktreeDecision(
        worktree,
        remove=remove,
        reason=reason,
        default_branch=default_branch,
    )


def gather_worktrees(
    root: Path,
    default_branch: str,
    *,
    run: Run = capture,
) -> list[AgentWorktree]:
    """
    Return each worktree under the main checkout's .claude/worktrees/, but *root*'s own.

    *root* is any worktree of the repository. A worktree whose directory is gone is
    left out: `git worktree prune` is what forgets it. Raises GitStepError when git
    cannot say what a worktree holds.
    """
    entries = _worktree_entries(root, run=run)
    main = _worktree_path(entries[0])
    here = Path(local.git(root, "rev-parse", "--show-toplevel", run=run).strip())
    return [
        _agent_worktree(main, lines, default_branch, run=run)
        for lines in entries[1:]
        if _worktree_path(lines).is_relative_to(main / CLAUDE_WORKTREES)
        and _worktree_path(lines) != here.resolve()
        and not any(line.startswith("prunable") for line in lines)
    ]


def _worktree_entries(root: Path, *, run: Run) -> list[list[str]]:
    """Return `git worktree list --porcelain`'s entries as lines, the main one first."""
    listed = local.git(root, "worktree", "list", "--porcelain", run=run)
    return [lines for lines in map(str.splitlines, listed.split("\n\n")) if lines]


def _worktree_path(lines: list[str]) -> Path:
    return Path(lines[0].removeprefix("worktree ")).resolve()


def _agent_worktree(
    main: Path,
    lines: list[str],
    default_branch: str,
    *,
    run: Run,
) -> AgentWorktree:
    path = _worktree_path(lines)
    head = next(
        line.removeprefix("HEAD ") for line in lines if line.startswith("HEAD ")
    )
    return AgentWorktree(
        path=path.relative_to(main),
        branch=next(
            (
                line.removeprefix("branch refs/heads/")
                for line in lines
                if line.startswith("branch ")
            ),
            "",
        ),
        locked=any(line.startswith("locked") for line in lines),
        changed=bool(local.git(path, "status", "--porcelain", run=run).strip()),
        ahead=_count_ahead(main, default_branch, head, run=run),
    )


@dataclass(frozen=True)
class WorktreeRemovalFailure:
    """A worktree `git worktree remove` refused, at *path*, with git's *stderr*."""

    path: Path
    stderr: str


@dataclass(frozen=True)
class WorktreePrune:
    """
    What pruning the agents' worktrees decided, and what came of it.

    *removed* holds the decisions carried out, or in a plan not yet carried out, those
    it would carry out; *failures* the worktrees git refused to remove.
    """

    decisions: list[WorktreeDecision]
    removed: list[WorktreeDecision]
    failures: list[WorktreeRemovalFailure]


def plan_worktree_prune(decisions: Sequence[WorktreeDecision]) -> WorktreePrune:
    """Return the plan that removes each of *decisions*' worktrees it lets go."""
    return WorktreePrune(
        list(decisions),
        removed=[decision for decision in decisions if decision.remove],
        failures=[],
    )


def remove_worktrees(
    root: Path,
    planned: WorktreePrune,
    *,
    run: Run = capture,
) -> WorktreePrune:
    """
    Remove each worktree *planned* lets go, from the checkout *root*; return what came.

    Run it before deleting branches: git deletes no branch a worktree has checked out.
    First forgets the worktrees whose directory is gone. Removes with plain
    `git worktree remove`, which refuses a worktree whose files changed since it was
    checked: that is a failure of the result. Raises GitStepError when git cannot list
    or forget them.
    """
    local.git(root, "worktree", "prune", run=run)
    main = _worktree_path(_worktree_entries(root, run=run)[0])
    removed = [
        (decision, _remove_worktree(main, decision, run=run))
        for decision in planned.removed
    ]
    return replace(
        planned,
        removed=[decision for decision, failure in removed if failure is None],
        failures=[failure for _, failure in removed if failure is not None],
    )


def _remove_worktree(
    main: Path,
    decision: WorktreeDecision,
    *,
    run: Run,
) -> WorktreeRemovalFailure | None:
    path = decision.worktree.path
    result = run(["git", "worktree", "remove", str(main / path)], main)
    if result.returncode != 0:
        return WorktreeRemovalFailure(path, result.stderr.strip())
    return None
