"""
Bring one checkout in line with GitHub: its default branch current, merged ones gone.

A checkout with uncommitted changes is never switched, one on a branch that has not
merged is switched only when forced, and a branch with commits its default branch lacks
is never deleted: each is someone's work, and is reported instead. Which branches go
follows prune-branches: those whose latest pull request merged, on GitHub and locally,
and the worktrees and branches Claude Code's agents left with nothing unmerged.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path

from iglootools.github import local, prune, worktree
from iglootools.github.client import GitHub, GitHubError, Run, capture
from iglootools.github.local import GitStepError
from iglootools.github.worktree import FastForwardAction
from iglootools.workspace.clone import CloneFailure
from iglootools.workspace.repositories import OrganizationRepository


class SyncStepKind(StrEnum):
    """What sync did to a checkout, or would do in a dry run."""

    SWITCHED = "switched"
    FAST_FORWARDED = "fast-forwarded"
    INSTALLED = "installed"


@dataclass(frozen=True)
class SyncStep:
    """
    One thing sync did to a checkout, with the fields its kind uses.

    A switch goes from *from_branch*, empty for a detached HEAD, to *branch*; a
    fast-forward moves *branch*; an install runs *commands* in turn.
    """

    kind: SyncStepKind
    branch: str = ""
    from_branch: str = ""
    commands: tuple[tuple[str, ...], ...] = ()


class SyncWarningKind(StrEnum):
    """What sync left alone on purpose, though it is not as sync would leave it."""

    LEFT_UNMERGED = "left-unmerged"
    UNCOMMITTED_ON_MERGED = "uncommitted-on-merged"


@dataclass(frozen=True)
class SyncWarning:
    """
    What sync left alone on purpose, with the fields its kind uses.

    *branch* is the branch the checkout was left on, empty for a detached HEAD; for a
    branch that has not merged, *base* is the branch a forced sync would switch to, and
    *decision* why prune keeps the branch, None when it is no branch.
    """

    kind: SyncWarningKind
    branch: str
    base: str = ""
    decision: prune.Decision | None = None


class SyncProblemKind(StrEnum):
    """What sync could not bring in line, and needs a person."""

    UNCOMMITTED_CHANGES = "uncommitted-changes"
    DIVERGED = "diverged"
    BASE_HAS_CHANGES = "base-has-changes"
    DIFFERS_FROM_ORIGIN = "differs-from-origin"
    INSTALL_FAILED = "install-failed"


@dataclass(frozen=True)
class SyncProblem:
    """
    What sync could not bring in line, with the fields its kind uses.

    *branch* is the branch concerned, empty for a detached HEAD; *checkout* the other
    checkout whose changes kept *branch* from a fast-forward; *command* the install
    step that failed, and *output* the last line it printed.
    """

    kind: SyncProblemKind
    branch: str = ""
    checkout: Path | None = None
    command: tuple[str, ...] = ()
    output: str = ""


type SyncFailure = SyncProblem | GitStepError | GitHubError | CloneFailure
"""A problem sync found, or the error of the git, GitHub or fetch step stopping it."""


@dataclass(frozen=True)
class OtherWorktree:
    """
    A worktree of the checkout's repository other than the checkout itself.

    *path* is relative to the checkout when inside it, as an agent's is; *branch* is
    empty for a detached HEAD; *kept* is why prune kept it, when it decided.
    """

    path: Path
    branch: str
    locked: bool
    kept: prune.WorktreeDecision | None = None


@dataclass(frozen=True)
class SyncResult:
    """
    What sync did to one checkout.

    *steps* says what sync changed itself (or would, in a dry run), *worktrees_pruned*
    and *branches_pruned* what pruning did, *kept* the branches left in place,
    *worktrees* the checkout's other worktrees, *warnings* what was left alone on
    purpose, and *problems* what needs a person, besides the pruning's own.
    """

    name: str
    steps: list[SyncStep] = field(default_factory=list[SyncStep])
    worktrees_pruned: prune.WorktreePrune | None = None
    branches_pruned: list[prune.Pruned] = field(default_factory=list[prune.Pruned])
    kept: list[prune.Decision] = field(default_factory=list[prune.Decision])
    worktrees: list[OtherWorktree] = field(default_factory=list[OtherWorktree])
    warnings: list[SyncWarning] = field(default_factory=list[SyncWarning])
    problems: list[SyncFailure] = field(default_factory=list[SyncFailure])


def sync_one(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    force: bool,
    dry_run: bool,
    install: bool = False,
    run: Run = capture,
    tools: Run = capture,
) -> SyncResult:
    """
    Sync the checkout at *path* of *repository*, after clone has fetched it.

    Switches a clean checkout to the default branch when the branch it is on merged,
    or whatever it is on when *force*, and warns of one it leaves on unmerged work.
    Fast-forwards the default branch where safe and checks it matches origin's,
    removes the agents' worktrees with nothing unmerged, deletes the branches whose
    pull request merged and the agents' with nothing unmerged, and lists the branches
    kept and the other worktrees. Then, when *install*, installs the project's tools and
    dependencies as they now stand, running mise with *tools*. A dry run changes nothing
    and says what it would do. Each failure is a problem of its result, never an
    exception.
    """
    tidied = _tidy(
        path,
        repository,
        github,
        force=force,
        fast_forward=True,
        dry_run=dry_run,
        run=run,
    )
    if not install:
        return tidied
    installed = install_tools(path, dry_run=dry_run, run=tools)
    return replace(
        tidied,
        steps=[*tidied.steps, *installed.steps],
        problems=[*tidied.problems, *installed.problems],
    )


MISE_STEPS = (("mise", "install"), ("mise", "deps", "install"))
"""What brings a checkout's tools, then its dependencies, in line with its files."""


def install_tools(path: Path, *, dry_run: bool, run: Run) -> SyncResult:
    """
    Run `mise install`, then `mise deps install`, in the checkout at *path*.

    Sync moves the files that pin the tools (mise.toml, mise.lock) and the dependencies
    (uv.lock, a package manager's lock); these bring the checkout's own installs in line
    with them, so its tasks run with what it now pins. A checkout with no mise.toml has
    nothing to install. The first step to fail stops the second, as a problem.
    """
    if not (path / "mise.toml").is_file():
        return SyncResult(path.name)
    installed = SyncResult(
        path.name,
        steps=[SyncStep(SyncStepKind.INSTALLED, commands=MISE_STEPS)],
    )
    if dry_run:
        return installed
    for step in MISE_STEPS:
        result = run(list(step), path)
        if result.returncode != 0:
            lines = (result.stderr or result.stdout).strip().splitlines()
            return SyncResult(
                path.name,
                problems=[
                    SyncProblem(
                        SyncProblemKind.INSTALL_FAILED,
                        command=step,
                        output=lines[-1] if lines else "",
                    ),
                ],
            )
    return installed


def prune_one(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    dry_run: bool,
    run: Run = capture,
) -> SyncResult:
    """
    Delete the merged branches of the checkout at *path*, after it was fetched.

    What sync does without moving the default branch: leaves a clean checkout on a
    merged branch for the default branch, removes the agents' worktrees with nothing
    unmerged, deletes the branches whose pull request merged, on GitHub and locally,
    and the agents' with nothing unmerged. A branch with commits the default branch
    lacks is kept, and every branch kept is listed with why.
    """
    return _tidy(
        path,
        repository,
        github,
        force=False,
        fast_forward=False,
        dry_run=dry_run,
        run=run,
    )


def _tidy(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    force: bool,
    fast_forward: bool,
    dry_run: bool,
    run: Run,
) -> SyncResult:
    base = repository.default_branch
    try:
        default_branch, branches = prune.gather(
            github,
            repository.repository,
            local.local_branches(path, run=run),
        )
        branches = prune.count_local_work(path, default_branch, branches, run=run)
        decisions = prune.plan(branches, default_branch)
        switched = (
            _switch_to_base(
                path,
                base,
                decisions,
                force=force,
                dry_run=dry_run,
                run=run,
            )
            if fast_forward
            else _leave_merged(path, base, decisions, dry_run=dry_run, run=run)
        )
        moved = (
            _fast_forward(path, base, dry_run=dry_run, run=run)
            if fast_forward
            else SyncResult(path.name)
        )
        # Before the branches: git deletes none a worktree has checked out.
        removed = prune.prune_worktrees(path, base, dry_run=dry_run, run=run)
        # In a dry run the switch has not happened, so delete from where it would
        # leave the checkout, not from where it still is.
        current = (
            base
            if switched.steps
            else local.git(path, "branch", "--show-current", run=run).strip()
        )
        pruned = _prune(
            path,
            repository,
            github,
            decisions,
            current,
            dry_run=dry_run,
            run=run,
        )
        return SyncResult(
            repository.name,
            steps=[*switched.steps, *moved.steps],
            worktrees_pruned=removed,
            branches_pruned=pruned.branches_pruned,
            kept=pruned.kept,
            worktrees=other_worktrees(
                path,
                kept_because={
                    decision.worktree.path: decision
                    for decision in removed.decisions
                    if not decision.remove
                },
                run=run,
            ),
            warnings=switched.warnings,
            problems=[*switched.problems, *moved.problems],
        )
    except (GitStepError, GitHubError) as error:
        return SyncResult(repository.name, problems=[error])


def _switch_to_base(
    path: Path,
    base: str,
    decisions: list[prune.Decision],
    *,
    force: bool,
    dry_run: bool,
    run: Run,
) -> SyncResult:
    current = local.git(path, "branch", "--show-current", run=run).strip()
    if local.git(path, "status", "--porcelain", run=run).strip():
        return SyncResult(
            path.name,
            problems=[SyncProblem(SyncProblemKind.UNCOMMITTED_CHANGES, branch=current)],
        )
    if current == base:
        return SyncResult(path.name)
    merged = {decision.branch.name for decision in decisions if decision.delete}
    if current not in merged and not force:
        return SyncResult(
            path.name,
            warnings=[
                SyncWarning(
                    SyncWarningKind.LEFT_UNMERGED,
                    current,
                    base=base,
                    decision=next(
                        (d for d in decisions if d.branch.name == current),
                        None,
                    ),
                ),
            ],
        )
    switched = SyncResult(
        path.name,
        steps=[SyncStep(SyncStepKind.SWITCHED, branch=base, from_branch=current)],
    )
    if not dry_run:
        local.git(path, "switch", "-q", base, run=run)
    return switched


def _leave_merged(
    path: Path,
    base: str,
    decisions: list[prune.Decision],
    *,
    dry_run: bool,
    run: Run,
) -> SyncResult:
    """
    Switch the checkout to *base* when the branch it is on is about to be deleted.

    Pruning, unlike sync, leaves a checkout on any other branch where it is, and only
    warns when one with uncommitted changes holds its merged branch in place.
    """
    current = local.git(path, "branch", "--show-current", run=run).strip()
    merged = {decision.branch.name for decision in decisions if decision.delete}
    if current not in merged:
        return SyncResult(path.name)
    if local.git(path, "status", "--porcelain", run=run).strip():
        return SyncResult(
            path.name,
            warnings=[SyncWarning(SyncWarningKind.UNCOMMITTED_ON_MERGED, current)],
        )
    switched = SyncResult(
        path.name,
        steps=[SyncStep(SyncStepKind.SWITCHED, branch=base, from_branch=current)],
    )
    if not dry_run:
        local.git(path, "switch", "-q", base, run=run)
    return switched


def _fast_forward(path: Path, base: str, *, dry_run: bool, run: Run) -> SyncResult:
    result = worktree.fast_forward(path, base, dry_run=dry_run, run=run)
    moved = SyncResult(
        path.name,
        steps=[SyncStep(SyncStepKind.FAST_FORWARDED, branch=base)],
    )
    match result.action:
        case FastForwardAction.UP_TO_DATE:
            return SyncResult(path.name)
        case FastForwardAction.MOVE_REF | FastForwardAction.MERGE if dry_run:
            return moved
        case FastForwardAction.MOVE_REF | FastForwardAction.MERGE:
            return _check_matches_origin(path, base, moved, run=run)
        case FastForwardAction.DIVERGED:
            return SyncResult(
                path.name,
                problems=[SyncProblem(SyncProblemKind.DIVERGED, branch=base)],
            )
        case FastForwardAction.HAS_CHANGES:
            return SyncResult(
                path.name,
                problems=[
                    SyncProblem(
                        SyncProblemKind.BASE_HAS_CHANGES,
                        branch=base,
                        checkout=result.checkout,
                    ),
                ],
            )


def _check_matches_origin(
    path: Path,
    base: str,
    moved: SyncResult,
    *,
    run: Run,
) -> SyncResult:
    ours = local.git(path, "rev-parse", f"refs/heads/{base}", run=run).strip()
    theirs = local.git(path, "rev-parse", f"refs/remotes/origin/{base}", run=run)
    if ours == theirs.strip():
        return moved
    return replace(
        moved,
        problems=[SyncProblem(SyncProblemKind.DIFFERS_FROM_ORIGIN, branch=base)],
    )


def _prune(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    decisions: list[prune.Decision],
    current: str,
    *,
    dry_run: bool,
    run: Run,
) -> SyncResult:
    pruned = [
        prune.delete_merged(
            github,
            repository.repository,
            decision,
            path,
            current=current,
            dry_run=dry_run,
            run=run,
        )
        for decision in decisions
        if decision.delete
    ]
    if not dry_run and any(decision.delete for decision in decisions):
        local.git(path, "fetch", "-q", "--prune", "origin", run=run)
    return SyncResult(
        path.name,
        branches_pruned=pruned,
        kept=[decision for decision in decisions if not decision.delete],
    )


def other_worktrees(
    path: Path,
    *,
    kept_because: Mapping[Path, prune.WorktreeDecision] | None = None,
    run: Run = capture,
) -> list[OtherWorktree]:
    """
    Return each worktree of *path*'s repository other than *path* itself.

    A worktree inside the checkout, as an agent's under `.claude/worktrees/` is, has
    its path relative to it, and carries why prune kept it when *kept_because*, keyed
    by that relative path, says.
    """
    entries = local.git(path, "worktree", "list", "--porcelain", run=run).split("\n\n")
    here = path.resolve()
    reasons = kept_because or {}
    return [
        _other_worktree(lines, here, reasons)
        for lines in map(str.splitlines, entries)
        if lines and Path(lines[0].removeprefix("worktree ")).resolve() != here
    ]


def _other_worktree(
    lines: list[str],
    here: Path,
    reasons: Mapping[Path, prune.WorktreeDecision],
) -> OtherWorktree:
    where = Path(lines[0].removeprefix("worktree ")).resolve()
    shown = where.relative_to(here) if where.is_relative_to(here) else where
    branch = next(
        (
            line.removeprefix("branch refs/heads/")
            for line in lines
            if line.startswith("branch ")
        ),
        "",
    )
    return OtherWorktree(
        shown,
        branch,
        locked=any(line.startswith("locked") for line in lines),
        kept=reasons.get(shown),
    )
