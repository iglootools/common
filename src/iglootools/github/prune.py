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
from iglootools.github.client import GitHub, GitHubError, Repository, Run, capture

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


@dataclass(frozen=True)
class Decision:
    """Whether prune deletes a branch, and why."""

    branch: Branch
    delete: bool
    reason: str


def decide(branch: Branch, default_branch: str) -> Decision:
    """Decide whether to delete *branch*, and why."""
    match branch:
        case Branch(name=name) if name == default_branch:
            return Decision(branch, delete=False, reason="default branch")
        case Branch(protected=True):
            return Decision(branch, delete=False, reason="protected")
        case Branch(pull=PullState.MERGED, pull_number=number, ahead=ahead) if ahead:
            return Decision(
                branch,
                delete=False,
                reason=f"{ahead} commit(s) pushed after #{number} merged",
            )
        case Branch(pull=PullState.MERGED, pull_number=number):
            return Decision(branch, delete=True, reason=f"#{number} merged")
        case Branch(pull=PullState.OPEN, pull_number=number):
            return Decision(branch, delete=False, reason=f"#{number} open")
        case Branch(pull=PullState.CLOSED, pull_number=number):
            return Decision(
                branch,
                delete=False,
                reason=f"#{number} closed without merging",
            )
        case Branch(is_claude_code=True, local_ahead=ahead) if ahead:
            return Decision(
                branch,
                delete=False,
                reason=f"{ahead} commit(s) {default_branch} lacks",
            )
        case Branch(is_claude_code=True):
            return Decision(
                branch,
                delete=True,
                reason=f"Claude Code's, nothing {default_branch} lacks",
            )
        case _:
            return Decision(branch, delete=False, reason="no pull request")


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
        return PullState.MERGED, latest["number"]
    state = PullState.OPEN if latest["state"] == "open" else PullState.CLOSED
    return state, latest["number"]


def gather(
    github: GitHub,
    repository: Repository,
    local_branches: Sequence[str],
) -> tuple[str, list[Branch]]:
    """
    Return the default branch, and every other branch on GitHub or in the checkout.

    Each branch comes with its latest pull request's state.
    """
    default_branch = github.get(f"/repos/{repository.slug}")["default_branch"]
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


@dataclass(frozen=True)
class Pruned:
    """What deleting one merged branch did, or would do, and what kept part of it."""

    done: list[str]
    problems: list[str]


def delete_merged(
    github: GitHub,
    repository: Repository,
    decision: Decision,
    root: Path | None,
    *,
    current: str,
    dry_run: bool,
    run: Run = capture,
) -> Pruned:
    """
    Delete the branch *decision* chose, on GitHub and in the checkout at *root*.

    *root* is None when there is no checkout of *repository* to clean. The branch the
    checkout is on (*current*) is kept, and so is a local one `git branch -d` refuses,
    holding commits the default branch lacks: each is a problem of the result. A dry run
    changes nothing and says what it would do. Raises GitHubError when GitHub refuses.

    A Claude Code branch is deleted with `-D`: it has no upstream, so `-d` would weigh
    it against whatever the checkout is on, and decide already found each of its commits
    in origin's default branch. Git still refuses one a worktree has checked out.
    """
    branch = decision.branch
    verb = "would delete" if dry_run else "deleted"
    if branch.on_remote and not dry_run:
        delete_remote(github, repository, branch.name)
    remote = (
        [f"{verb} {branch.name} on GitHub ({decision.reason})"]
        if branch.on_remote
        else []
    )
    locally = f"{verb} the local {branch.name} ({decision.reason})"
    if root is None or not branch.local:
        return Pruned(remote, [])
    if branch.name == current:
        return Pruned(remote, [f"kept the local {branch.name}: it is checked out"])
    if dry_run:
        return Pruned([*remote, locally], [])
    delete = "-D" if branch.is_claude_code else "-d"
    result = run(["git", "branch", "-q", delete, branch.name], root)
    if result.returncode != 0:
        return Pruned(
            remote,
            [f"kept the local {branch.name}: {result.stderr.strip()}"],
        )
    return Pruned([*remote, locally], [])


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


@dataclass(frozen=True)
class WorktreeDecision:
    """Whether prune removes an agent's worktree, and why."""

    worktree: AgentWorktree
    remove: bool
    reason: str


def decide_worktree(worktree: AgentWorktree, default_branch: str) -> WorktreeDecision:
    """
    Decide whether to remove *worktree*, and why.

    Claude Code locks an agent's worktree while the agent runs, so a locked one is
    kept: the agent may still be working in it.
    """
    match worktree:
        case AgentWorktree(locked=True):
            return WorktreeDecision(
                worktree,
                remove=False,
                reason="locked, so an agent may still be using it",
            )
        case AgentWorktree(changed=True):
            return WorktreeDecision(
                worktree,
                remove=False,
                reason="uncommitted changes",
            )
        case AgentWorktree(ahead=ahead) if ahead:
            return WorktreeDecision(
                worktree,
                remove=False,
                reason=f"{ahead} commit(s) {default_branch} lacks",
            )
        case _:
            return WorktreeDecision(
                worktree,
                remove=True,
                reason=f"nothing {default_branch} lacks",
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
class WorktreePrune:
    """What pruning the agents' worktrees decided, did or would do, and what failed."""

    decisions: list[WorktreeDecision]
    done: list[str]
    problems: list[str]


def prune_worktrees(
    root: Path,
    default_branch: str,
    *,
    dry_run: bool,
    run: Run = capture,
) -> WorktreePrune:
    """
    Remove each agent's worktree that decide_worktree lets go, from the checkout *root*.

    Run it before deleting branches: git deletes no branch a worktree has checked out.
    Removes with plain `git worktree remove`, which refuses a worktree whose files
    changed since it was checked: that is a problem of the result. A dry run changes
    nothing and says what it would do. Raises GitStepError when git cannot list them.
    """
    if not dry_run:
        local.git(root, "worktree", "prune", run=run)
    main = _worktree_path(_worktree_entries(root, run=run)[0])
    decisions = [
        decide_worktree(worktree, default_branch)
        for worktree in gather_worktrees(root, default_branch, run=run)
    ]
    removed = [
        _remove_worktree(main, decision, dry_run=dry_run, run=run)
        for decision in decisions
        if decision.remove
    ]
    return WorktreePrune(
        decisions,
        done=[line for done, _ in removed for line in done],
        problems=[line for _, problems in removed for line in problems],
    )


def _remove_worktree(
    main: Path,
    decision: WorktreeDecision,
    *,
    dry_run: bool,
    run: Run,
) -> tuple[list[str], list[str]]:
    path = decision.worktree.path
    if dry_run:
        return [f"would remove the worktree {path} ({decision.reason})"], []
    result = run(["git", "worktree", "remove", str(main / path)], main)
    if result.returncode != 0:
        return [], [f"kept the worktree {path}: {result.stderr.strip()}"]
    return [f"removed the worktree {path} ({decision.reason})"], []
