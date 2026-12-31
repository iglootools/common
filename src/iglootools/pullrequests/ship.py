"""
Ship the commits checked out: branch, rebase, push, open a pull request, merge it.

For a mechanical change, such as a version bump, whose commit already says everything
its pull request would. The branch and the title come from that commit, so nothing is
left to decide between committing and merging.

It works in the checkout itself, not a temporary worktree, so that every step leaves the
commits on the branch checked out: after a failed check or a conflict, the fix is made
there, and running it again picks up from the pull request already open.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.pullrequests import landing, merge, pulls, watch
from iglootools.pullrequests.events import Branched, Opened, Pushed
from iglootools.pullrequests.merge import Outcome as MergeOutcome
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git import commitlint, local
from iglootools.tools.git.commitlint import Commit

BRANCH_SLUG_MAX_LENGTH = 50
"""How much of a commit's description its branch name keeps, cut between words."""

_NOT_IN_SLUG = re.compile(r"(?<!\d)\.|\.(?!\d)|[^a-z0-9.]+")
"""What a slug replaces. A dot stays only within a version: git refuses `x.lock`."""

_TRAILER = re.compile(r"[A-Za-z][\w-]*: \S")


class RefusalKind(StrEnum):
    """Why there is nothing to ship, or not without a person's decision."""

    NOTHING_TO_SHIP = auto()
    DETACHED = auto()
    UNCOMMITTED = auto()
    BRANCH_NEEDED = auto()
    BRANCH_TAKEN = auto()
    BRANCH_UNCONFIRMED = auto()
    BRANCH_NOT_APPLICABLE = auto()
    TITLE_NEEDED = auto()


@dataclass(frozen=True)
class Refusal:
    """
    Why the commits cannot ship as they are.

    *base* is the default branch, *branch* the one checked out, and *commits* how many
    commits it has that *base* lacks. *expected* is the
    branch they would go to, None when their title names none.
    """

    kind: RefusalKind
    base: str
    branch: str
    commits: int
    expected: str | None = None


@dataclass(frozen=True)
class CheckoutState:
    """
    What the checkout holds, read before deciding.

    *branch* is the one checked out, empty for a detached HEAD, *base* the default
    branch, *commits* those origin's *base* lacks, oldest first, and *clean* whether no
    tracked file has changes. *branches* are the names in use, here or on origin.
    """

    branch: str
    base: str
    commits: tuple[Commit, ...]
    clean: bool
    branches: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ShipPlan:
    """
    How the commits will ship: on *branch*, in a pull request into *base*.

    *creates_branch* says whether *branch* is created for them, because they were made
    on *base*, which then goes back to origin's.
    """

    branch: str
    base: str
    creates_branch: bool
    commits: tuple[Commit, ...]
    title: str
    body: str


def branch_name(subject: str) -> str | None:
    """
    Return the branch for a commit called *subject*, as `<type>/<scope>/<description>`.

    None when *subject* is no Conventional Commit, or leaves nothing to name it by.
    """
    found = commitlint.find_conventional(subject)
    if found is None:
        return None
    description = _shorten(_slug(found.description))
    scope = [slug for part in found.scope.split("/") if (slug := _slug(part))]
    return "/".join([found.type, *scope, description]) if description else None


def _slug(text: str) -> str:
    return _NOT_IN_SLUG.sub("-", text.lower()).strip("-")


def _shorten(slug: str) -> str:
    if len(slug) <= BRANCH_SLUG_MAX_LENGTH:
        return slug
    kept, separator, _ = slug[: BRANCH_SLUG_MAX_LENGTH + 1].rpartition("-")
    return kept if separator else slug[:BRANCH_SLUG_MAX_LENGTH]


def pull_body(commits: Sequence[Commit]) -> str:
    """Return the description: the one commit's body, or a line per commit."""
    match commits:
        case [commit]:
            return _without_trailers(commit.body)
        case _:
            return "\n".join(f"- {commit.subject}" for commit in commits)


def _without_trailers(body: str) -> str:
    """Return *body* without its last paragraph, when that holds only trailers."""
    rest, _, last = body.rpartition("\n\n")
    return rest if all(map(_TRAILER.match, last.splitlines())) else body


def plan_shipping(
    state: CheckoutState,
    *,
    branch: str | None = None,
    title: str | None = None,
) -> ShipPlan | Refusal:
    """
    Decide how the commits of *state* ship, or why they cannot.

    Commits made on the default branch go to *branch*, by default named after the only
    commit; those already on another branch stay there, and only ship when it has that
    name, or *branch* confirms it: it may be other work, left checked out. *title* is
    the pull request's, by default the only commit's subject.
    """

    def refuse(kind: RefusalKind) -> Refusal:
        return Refusal(kind, state.base, state.branch, len(state.commits))

    subject = state.commits[0].subject if len(state.commits) == 1 else None
    on_base = state.branch == state.base
    named = branch or branch_name(title or subject or "")
    target = named if on_base else state.branch
    if not state.branch:
        return refuse(RefusalKind.DETACHED)
    if not state.commits:
        return refuse(RefusalKind.NOTHING_TO_SHIP)
    if not state.clean:
        return refuse(RefusalKind.UNCOMMITTED)
    if branch is not None and not on_base and branch != state.branch:
        return refuse(RefusalKind.BRANCH_NOT_APPLICABLE)
    chosen_title = title or subject
    if chosen_title is None:
        return refuse(RefusalKind.TITLE_NEEDED)
    if target is None or target == state.base:
        return refuse(RefusalKind.BRANCH_NEEDED)
    if on_base and target in state.branches:
        return replace(refuse(RefusalKind.BRANCH_TAKEN), expected=target)
    if not on_base and named != state.branch:
        return replace(refuse(RefusalKind.BRANCH_UNCONFIRMED), expected=named)
    return ShipPlan(
        branch=target,
        base=state.base,
        creates_branch=on_base,
        commits=state.commits,
        title=chosen_title,
        body=pull_body(state.commits),
    )


def read_checkout(root: Path, base: str, *, run: Run = capture) -> CheckoutState:
    """
    Read what the checkout at *root* would ship on *base*, which it fetches first.

    Changes nothing but origin's remote-tracking *base*. Raises GitStepError when a git
    step fails.
    """
    local.git(root, "fetch", "-q", "origin", base, run=run)
    log = local.git(
        root,
        "log",
        "--no-merges",
        "--reverse",
        f"--format={commitlint.LOG_FORMAT}",
        f"origin/{base}..HEAD",
        run=run,
    )
    heads = local.git(root, "ls-remote", "-q", "--heads", "origin", run=run)
    changes = local.git(root, "status", "--porcelain", "--untracked-files=no", run=run)
    return CheckoutState(
        branch=local.git(root, "branch", "--show-current", run=run).strip(),
        base=base,
        commits=tuple(commitlint.parse_log(log)),
        clean=not changes,
        branches=frozenset(
            [
                *local.local_branches(root, run=run),
                *(line.partition("refs/heads/")[2] for line in heads.splitlines()),
            ],
        ),
    )


class RebaseError(RuntimeError):
    """
    Rebasing *branch* onto origin's *base* stopped, and was undone.

    *output* is what git said, conflicts included. The commits are on *branch* as they
    were.
    """

    def __init__(self, branch: str, base: str, output: str) -> None:
        """Build the error from the two branches and git's output."""
        super().__init__(branch, base, output)
        self.branch = branch
        self.base = base
        self.output = output


type ShipEvent = Branched | Pushed | Opened | watch.Waiting
"""A step of a shipment, as it happens."""

type Report = Callable[[ShipEvent], None]
"""Receives each event of a shipment as it happens."""


@dataclass(frozen=True)
class ShipResult:
    """The pull request opened or resumed, and how merging it ended, if asked to."""

    pull_number: int
    merge: MergeOutcome | None = None


def ship(
    root: Path,
    github: GitHub,
    repository: Repository,
    plan: ShipPlan,
    *,
    merge_it: bool,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    timeout: float = 1800,
    run: Run = capture,
) -> ShipResult:
    """
    Carry out *plan* in the checkout at *root*, and merge once green if *merge_it*.

    Leaves the checkout on the plan's branch: tidying it after the merge is the
    caller's. Safe to run again: it reuses the pull request open for the branch, whose
    title and description it leaves as they are. Raises RebaseError on a conflict,
    GitStepError when another git step fails, such as a push that would overwrite
    commits this clone has not seen, and GitHubError when GitHub refuses.
    """
    if plan.creates_branch:
        local.git(root, "switch", "-q", "-c", plan.branch, run=run)
        local.git(root, "branch", "-f", plan.base, f"origin/{plan.base}", run=run)
        report(Branched(plan.branch))
    _rebase(root, plan, run=run)
    _push(root, plan.branch, new=plan.creates_branch, run=run)
    report(Pushed(plan.branch))
    number = _open_or_resume(github, repository, plan, report)
    if not merge_it:
        return ShipResult(number)
    return ShipResult(
        number,
        merge.merge_when_green(
            github,
            repository,
            number,
            sleep=sleep,
            now=now,
            report=report,
            timeout=timeout,
            expected_head=local.resolve_pushed_head(root, plan.branch, run=run),
        ),
    )


def _rebase(root: Path, plan: ShipPlan, *, run: Run) -> None:
    result = run(["git", "rebase", "-q", f"origin/{plan.base}"], root)
    if result.returncode != 0:
        # Fails harmlessly when git refused before starting, such as a hook's refusal.
        run(["git", "rebase", "--abort"], root)
        # git names the conflicting files on standard output.
        said = "\n".join(filter(None, [result.stdout.strip(), result.stderr.strip()]))
        raise RebaseError(plan.branch, plan.base, said)


def _push(root: Path, branch: str, *, new: bool, run: Run) -> None:
    """
    Push *branch*, replacing only the commit this clone last saw there.

    The lease names that commit, or none for a *new* branch or one never seen on
    origin, so a branch someone else pushed is never replaced: without a lease, git
    compares with a remote-tracking ref that need not exist.
    """
    seen = "" if new else local.resolve_pushed_head(root, branch, run=run) or ""
    lease = f"--force-with-lease=refs/heads/{branch}:{seen}"
    local.git(root, "push", "-q", "-u", lease, "origin", branch, run=run)


def _open_or_resume(
    github: GitHub,
    repository: Repository,
    plan: ShipPlan,
    report: Report,
) -> int:
    state, number = pulls.latest_pull(github, repository, plan.branch)
    if state is pulls.PullState.OPEN and number is not None:
        report(Opened(repository, number, resumed=True))
        return number
    return landing.propose(
        github,
        repository,
        head=plan.branch,
        base=plan.base,
        title=plan.title,
        body=plan.body,
        report=report,
    )
