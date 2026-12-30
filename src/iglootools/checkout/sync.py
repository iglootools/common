"""
Bring one checkout in line with GitHub: its default branch current, merged ones gone.

A clean checkout is switched to its default branch from whatever it is on, and the
branch it leaves is kept unless it merged. A checkout with uncommitted changes is never
switched, unless forced, which stashes the changes first. A branch with commits its
default branch lacks is never deleted. Each of these is someone's work, and is reported.
Which branches go follows prune-branches: those whose latest pull request merged, on
GitHub and locally, and the worktrees and branches Claude Code's agents left with
nothing unmerged. Last, the project's pins on iglootools/common are compared with its
newest release, which sync reports and leaves to adopt-common.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum, auto
from pathlib import Path

from iglootools import pins
from iglootools.checkout.clone import CloneFailure, fetch_origin
from iglootools.git import agentworktrees, local, worktree
from iglootools.git.local import GitStepError
from iglootools.git.worktree import FastForwardAction
from iglootools.github.client import GitHub, GitHubError
from iglootools.github.repositories import OrganizationRepository
from iglootools.process import Run, capture
from iglootools.pullrequests import prune
from iglootools.versions import Version, parse_version


class SyncStepKind(StrEnum):
    """What sync did to a checkout, or would do in a dry run."""

    STASHED = auto()
    SWITCHED = auto()
    FAST_FORWARDED = auto()
    INSTALLED = auto()


@dataclass(frozen=True)
class SyncStep:
    """
    One thing sync did to a checkout, with the fields its kind uses.

    A stash saves the uncommitted changes on *branch*, empty for a detached HEAD at
    *head*, under *message*. A switch goes from *from_branch*, empty for a detached
    HEAD at *head*, to *branch*. Both carry *left*, prune's decision on the branch the
    checkout leaves, None for a detached HEAD. A fast-forward moves *branch*; an
    install runs *commands* in turn.
    """

    kind: SyncStepKind
    branch: str = ""
    from_branch: str = ""
    head: str = ""
    message: str = ""
    left: prune.Decision | None = None
    commands: tuple[tuple[str, ...], ...] = ()


MISE_STEPS = (("mise", "install"), ("mise", "deps", "install"))
"""What brings a checkout's tools, then its dependencies, in line with its files."""


class SyncWarningKind(StrEnum):
    """What sync left alone on purpose, though it is not as sync would leave it."""

    SWITCHED_FROM_UNMERGED = auto()
    STASHED = auto()
    UNCOMMITTED_ON_MERGED = auto()
    COMMON_OUTDATED = auto()
    COMMON_PINS_WRONG = auto()


@dataclass(frozen=True)
class SyncWarning:
    """
    What sync left alone on purpose, or did to someone's work, with its kind's fields.

    *branch* is the branch concerned, empty for a detached HEAD at *head*. A switch
    from unmerged work went to *base*, and *decision* is why prune keeps the branch,
    None when it is no branch. A stash saved the changes on *branch* under *message*,
    and *decision* says whether the branch is deleted. Outdated pins on common are at
    *pinned*, older than its *newest* release.
    """

    kind: SyncWarningKind
    branch: str = ""
    base: str = ""
    head: str = ""
    message: str = ""
    decision: prune.Decision | None = None
    pinned: Version | None = None
    newest: Version | None = None


class SyncProblemKind(StrEnum):
    """What sync could not bring in line, and needs a person."""

    UNCOMMITTED_CHANGES = auto()
    DIVERGED = auto()
    BASE_HAS_CHANGES = auto()
    DIFFERS_FROM_ORIGIN = auto()
    INSTALL_FAILED = auto()


@dataclass(frozen=True)
class SyncProblem:
    """
    What sync could not bring in line, with the fields its kind uses.

    *branch* is the branch concerned, empty for a detached HEAD; *base* the default
    branch a forced sync would stash the uncommitted changes on *branch* to switch to,
    empty when *branch* is the default branch; *checkout* the other checkout whose
    changes kept *branch* from a fast-forward; *command* the install step that failed,
    and *output* the last line it printed.
    """

    kind: SyncProblemKind
    branch: str = ""
    base: str = ""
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
    kept: agentworktrees.WorktreeDecision | None = None


@dataclass(frozen=True)
class SyncPlan:
    """
    What sync will do to one checkout, decided before it changes anything.

    *steps* are sync's own (a switch, a fast-forward, an install), in the order they
    run, and *fast_forward* how the fast-forward moves the default branch. Pruning
    runs between the fast-forward and the install: *worktrees* decides on each agent's
    worktree, and *deletions* are the merged branches to delete, in turn. *kept* are
    the branches left in place, *warnings* what sync leaves alone on purpose, and
    *problems* what it found that needs a person.
    """

    name: str
    steps: list[SyncStep] = field(default_factory=list[SyncStep])
    fast_forward: worktree.FastForwardPlan | None = None
    worktrees: list[agentworktrees.WorktreeDecision] = field(
        default_factory=list[agentworktrees.WorktreeDecision],
    )
    deletions: list[prune.Deletion] = field(default_factory=list[prune.Deletion])
    kept: list[prune.Decision] = field(default_factory=list[prune.Decision])
    warnings: list[SyncWarning] = field(default_factory=list[SyncWarning])
    problems: list[SyncProblem] = field(default_factory=list[SyncProblem])


@dataclass(frozen=True)
class SyncResult:
    """
    What sync did to one checkout: its plan, and what came of each step.

    *plan* is None when sync stopped before deciding one. *steps* are the plan's
    steps carried out, or all of them in a dry run; *worktrees_pruned* and
    *branches_pruned* what came of pruning, or what it would do; *worktrees* the
    checkout's other worktrees; *pin_warnings* what is wrong with the project's pins on
    common; and *problems* what needs a person, besides the pruning's own: the plan's,
    then what carrying it out met.
    """

    name: str
    plan: SyncPlan | None = None
    steps: list[SyncStep] = field(default_factory=list[SyncStep])
    worktrees_pruned: agentworktrees.WorktreePrune | None = None
    branches_pruned: list[prune.Pruned] = field(default_factory=list[prune.Pruned])
    worktrees: list[OtherWorktree] = field(default_factory=list[OtherWorktree])
    pin_warnings: list[SyncWarning] = field(default_factory=list[SyncWarning])
    problems: list[SyncFailure] = field(default_factory=list[SyncFailure])

    @property
    def kept(self) -> list[prune.Decision]:
        """Return the branches the plan left in place."""
        return self.plan.kept if self.plan else []

    @property
    def warnings(self) -> list[SyncWarning]:
        """
        Return what the plan left alone on purpose, and what the steps did to work.

        A stash, and a switch away from a branch that stays, are warnings once carried
        out, or in a dry run, so one that ran before a failure is still reported. The
        pins on common come last.
        """
        return [
            *(self.plan.warnings if self.plan else []),
            *(
                warning
                for warning in map(_step_warning, self.steps)
                if warning is not None
            ),
            *self.pin_warnings,
        ]


def _step_warning(step: SyncStep) -> SyncWarning | None:
    """Return the warning a stash, or a switch away from unmerged work, makes."""
    match step:
        case SyncStep(kind=SyncStepKind.STASHED):
            return SyncWarning(
                SyncWarningKind.STASHED,
                step.branch,
                head=step.head,
                message=step.message,
                decision=step.left,
            )
        case SyncStep(kind=SyncStepKind.SWITCHED, left=left) if not (
            left and left.delete
        ):
            return SyncWarning(
                SyncWarningKind.SWITCHED_FROM_UNMERGED,
                step.from_branch,
                base=step.branch,
                head=step.head,
                decision=left,
            )
        case _:
            return None


@dataclass(frozen=True)
class SyncFacts:
    """
    What sync reads from a checkout and from GitHub before it decides anything.

    *path* is the checkout, *base* the repository's default branch, and *decisions*
    prune's on every other branch. *current* is the branch the checkout is on, empty
    for a detached HEAD, *head* the abbreviated commit it is at, and *clean* whether it
    has no changes, untracked files included. *base_state* is where
    *base* stands against origin's, None when sync does not fast-forward.
    *agent_worktrees* are the worktrees Claude Code's agents left, their commits
    counted against *base*, and *has_mise_toml* whether the checkout pins tools to
    install.
    """

    name: str
    path: Path
    base: str
    decisions: list[prune.Decision]
    current: str
    head: str
    clean: bool
    base_state: worktree.BaseState | None
    agent_worktrees: list[agentworktrees.AgentWorktree]
    has_mise_toml: bool


def sync_one(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    force: bool,
    dry_run: bool,
    install: bool = False,
    newest_common: Version | None = None,
    run: Run = capture,
    tools: Run = capture,
) -> SyncResult:
    """
    Sync the checkout at *path* of *repository*, after clone has fetched it.

    Switches a clean checkout to the default branch from whatever it is on, and warns
    when the branch it leaves has not merged. One with uncommitted changes stays where
    it is, as a problem, unless *force*: then sync stashes the changes, switches, and
    warns of the stash. Fast-forwards the default branch where safe and checks it
    matches origin's, removes the agents' worktrees with nothing unmerged, deletes the
    branches whose pull request merged and the agents' with nothing unmerged, and lists
    the branches kept and the other worktrees. Then, when *install*, installs the
    project's tools and dependencies as they now stand, running mise with *tools*.
    Last, warns when the pins on common are wrong or older than *newest_common*. A dry
    run returns the plan and changes nothing. Each failure is a problem of its result,
    never an exception.
    """
    result = _sync(
        path,
        repository,
        github,
        mode=_Mode(force=force, fast_forward=True, install=install),
        dry_run=dry_run,
        run=run,
        tools=tools,
    )
    try:
        warnings = check_common_pins(path, repository, newest_common, run=run)
    except GitStepError as error:
        return replace(result, problems=[*result.problems, error])
    return replace(result, pin_warnings=warnings)


def check_common_pins(
    path: Path,
    repository: OrganizationRepository,
    newest: Version | None,
    *,
    run: Run = capture,
) -> list[SyncWarning]:
    """
    Return what is wrong with the pins on common in the checkout at *path*.

    That is what lint-common-pins finds, or a release older than *newest*, unless that
    is None. Checks nothing unless the checkout is at origin's default branch: on
    another commit, such as a branch started before the last adoption, the pins are not
    the project's current ones. Common itself is skipped, since it pins nothing of
    itself. Raises GitStepError when git cannot say which commit is checked out.
    """
    if repository.repository == pins.COMMON:
        return []
    head, current = (
        local.git(path, "rev-parse", ref, run=run).strip()
        for ref in ("HEAD", f"origin/{repository.default_branch}")
    )
    if head != current:
        return []
    linted = pins.lint(path, run=run)
    if linted.issues:
        return [SyncWarning(SyncWarningKind.COMMON_PINS_WRONG)]
    if not linted.count or newest is None:
        return []
    pinned = parse_version(linted.release)
    if pinned >= newest:
        return []
    return [SyncWarning(SyncWarningKind.COMMON_OUTDATED, pinned=pinned, newest=newest)]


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
    lacks is kept, and every branch kept is listed with why. A dry run returns the
    plan and changes nothing.
    """
    return _sync(
        path,
        repository,
        github,
        mode=_Mode(force=False, fast_forward=False, install=False),
        dry_run=dry_run,
        run=run,
        tools=capture,
    )


def prune_checkout(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    dry_run: bool,
) -> SyncResult:
    """Fetch the checkout at *path*, unless *dry_run*, then prune it as prune_one()."""
    fetched = None if dry_run else fetch_origin(path)
    if fetched:
        return SyncResult(repository.name, problems=[fetched])
    return prune_one(path, repository, github, dry_run=dry_run)


@dataclass(frozen=True)
class _Mode:
    """Whether sync forces the switch, fast-forwards the default branch and installs."""

    force: bool
    fast_forward: bool
    install: bool


def _sync(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    mode: _Mode,
    dry_run: bool,
    run: Run,
    tools: Run,
) -> SyncResult:
    try:
        facts = read_facts(
            path,
            repository,
            github,
            fast_forward=mode.fast_forward,
            run=run,
        )
    except (GitStepError, GitHubError) as error:
        # Nothing to tidy, but the tools can still be brought in line.
        planned = SyncPlan(
            repository.name,
            steps=_install_steps(
                install=mode.install,
                has_mise_toml=_has_mise_toml(path),
            ),
        )
        stopped = SyncResult(
            repository.name,
            planned,
            steps=planned.steps if dry_run else [],
            problems=[error],
        )
        return stopped if dry_run else _install(stopped, path, run=tools)
    planned = plan_sync(
        facts,
        force=mode.force,
        fast_forward=mode.fast_forward,
        install=mode.install,
    )
    if dry_run:
        return _planned(path, planned, run=run)
    return _install(tidy(path, repository, github, planned, run=run), path, run=tools)


def _install(result: SyncResult, path: Path, *, run: Run) -> SyncResult:
    """Carry out the install *result*'s plan holds, if it holds one, after the rest."""
    plan = result.plan
    if plan is None or SyncStepKind.INSTALLED not in {s.kind for s in plan.steps}:
        return result
    installed = install_tools(path, run=run)
    return replace(
        result,
        steps=[*result.steps, *installed.steps],
        problems=[*result.problems, *installed.problems],
    )


def read_facts(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    fast_forward: bool,
    run: Run = capture,
) -> SyncFacts:
    """
    Read what sync decides from, in the checkout at *path* and on GitHub.

    Changes nothing. Raises GitStepError when git cannot answer, GitHubError when
    GitHub cannot.
    """
    base = repository.default_branch
    default_branch, branches = prune.gather(
        github,
        repository.repository,
        local.local_branches(path, run=run),
    )
    branches = prune.count_local_work(path, default_branch, branches, run=run)
    return SyncFacts(
        name=repository.name,
        path=path,
        base=base,
        decisions=prune.plan(branches, default_branch),
        current=local.git(path, "branch", "--show-current", run=run).strip(),
        head=local.git(path, "rev-parse", "--short", "HEAD", run=run).strip(),
        clean=not local.git(path, "status", "--porcelain", run=run).strip(),
        base_state=worktree.read_base_state(path, base, run=run)
        if fast_forward
        else None,
        agent_worktrees=agentworktrees.gather_worktrees(path, base, run=run),
        has_mise_toml=_has_mise_toml(path),
    )


def _has_mise_toml(path: Path) -> bool:
    return (path / "mise.toml").is_file()


def plan_sync(
    facts: SyncFacts,
    *,
    force: bool,
    fast_forward: bool,
    install: bool,
) -> SyncPlan:
    """
    Decide what sync, or with neither *fast_forward* nor *install* prune, does.

    Sync switches a clean checkout to the default branch from any branch, and, when
    *force*, stashes the changes of one that is not clean first; prune only leaves a
    merged branch, and only when clean. The fast-forward is decided from where the
    switch leaves the checkout, and the branches are deleted from there too, the one
    it left included.
    """
    switched = _plan_switch(facts, force=force) if fast_forward else _plan_leave(facts)
    switching = SyncStepKind.SWITCHED in {step.kind for step in switched.steps}
    moved = (
        _plan_fast_forward(facts, switching=switching)
        if fast_forward and facts.base_state is not None
        else SyncPlan(facts.name)
    )
    current = facts.base if switching else facts.current
    return SyncPlan(
        facts.name,
        steps=[
            *switched.steps,
            *moved.steps,
            *_install_steps(install=install, has_mise_toml=facts.has_mise_toml),
        ],
        fast_forward=moved.fast_forward,
        worktrees=[
            agentworktrees.decide_worktree(found, facts.base)
            for found in facts.agent_worktrees
        ],
        deletions=[
            prune.plan_deletion(decision, current=current)
            for decision in facts.decisions
            if decision.delete
        ],
        kept=[decision for decision in facts.decisions if not decision.delete],
        warnings=switched.warnings,
        problems=[*switched.problems, *moved.problems],
    )


def _install_steps(*, install: bool, has_mise_toml: bool) -> list[SyncStep]:
    """
    Plan `mise install`, then `mise deps install`, when *install* and a mise.toml.

    Sync moves the files that pin the tools (mise.toml, mise.lock) and the dependencies
    (uv.lock, a package manager's lock); these bring the checkout's own installs in line
    with them, so its tasks run with what it now pins. A checkout with no mise.toml has
    nothing to install.
    """
    return (
        [SyncStep(SyncStepKind.INSTALLED, commands=MISE_STEPS)]
        if install and has_mise_toml
        else []
    )


def _plan_switch(facts: SyncFacts, *, force: bool) -> SyncPlan:
    """
    Plan the switch to the default branch, from any branch or a detached HEAD.

    Uncommitted changes keep the checkout where it is, as a problem, unless *force*
    and the checkout is off the default branch: then they are stashed first.
    """
    current, base = facts.current, facts.base
    match facts:
        case SyncFacts(clean=True) if current == base:
            return SyncPlan(facts.name)
        case SyncFacts() if current == base:
            return SyncPlan(
                facts.name,
                problems=[
                    SyncProblem(SyncProblemKind.UNCOMMITTED_CHANGES, branch=current),
                ],
            )
        case SyncFacts(clean=True):
            return _switch(facts)
        case SyncFacts() if not force:
            return SyncPlan(
                facts.name,
                problems=[
                    SyncProblem(
                        SyncProblemKind.UNCOMMITTED_CHANGES,
                        branch=current,
                        base=base,
                    ),
                ],
            )
        case _:
            return SyncPlan(
                facts.name,
                steps=[
                    SyncStep(
                        SyncStepKind.STASHED,
                        branch=current,
                        head=facts.head,
                        message=stash_message(current, facts.head),
                        left=_left(facts),
                    ),
                    *_switch(facts).steps,
                ],
            )


def stash_message(branch: str, head: str) -> str:
    """
    Return the message sync stashes the changes on *branch*, or at *head*, under.

    It is what `git stash list` shows, so it names the branch and that sync made it.
    """
    where = branch or f"a detached HEAD at {head}"
    return f"iglootools sync: uncommitted changes on {where}"


def _plan_leave(facts: SyncFacts) -> SyncPlan:
    """
    Plan the switch to the default branch when the branch it is on is to be deleted.

    Pruning, unlike sync, leaves a checkout on any other branch where it is, and only
    warns when one with uncommitted changes holds its merged branch in place.
    """
    merged = {d.branch.name for d in facts.decisions if d.delete}
    match facts:
        case SyncFacts(current=current) if current not in merged:
            return SyncPlan(facts.name)
        case SyncFacts(clean=False, current=current):
            return SyncPlan(
                facts.name,
                warnings=[SyncWarning(SyncWarningKind.UNCOMMITTED_ON_MERGED, current)],
            )
        case _:
            return _switch(facts)


def _switch(facts: SyncFacts) -> SyncPlan:
    return SyncPlan(
        facts.name,
        steps=[
            SyncStep(
                SyncStepKind.SWITCHED,
                branch=facts.base,
                from_branch=facts.current,
                head=facts.head,
                left=_left(facts),
            ),
        ],
    )


def _left(facts: SyncFacts) -> prune.Decision | None:
    """Return prune's decision on the branch the checkout is on, None when detached."""
    return next((d for d in facts.decisions if d.branch.name == facts.current), None)


def _plan_fast_forward(facts: SyncFacts, *, switching: bool) -> SyncPlan:
    """
    Plan the fast-forward of the default branch, from where the switch leaves it.

    A switch leaves the default branch checked out here, with no changes, since only a
    clean checkout is switched, or one whose changes were stashed first.
    """
    if facts.base_state is None:
        return SyncPlan(facts.name)
    state = (
        replace(facts.base_state, checkout=facts.path, clean=True)
        if switching
        else facts.base_state
    )
    planned = worktree.plan_fast_forward_from(state)
    base = facts.base
    match planned.action:
        case FastForwardAction.UP_TO_DATE:
            return SyncPlan(facts.name)
        case FastForwardAction.MOVE_REF | FastForwardAction.MERGE:
            return SyncPlan(
                facts.name,
                steps=[SyncStep(SyncStepKind.FAST_FORWARDED, branch=base)],
                fast_forward=planned,
            )
        case FastForwardAction.DIVERGED:
            return SyncPlan(
                facts.name,
                problems=[SyncProblem(SyncProblemKind.DIVERGED, branch=base)],
            )
        case FastForwardAction.HAS_CHANGES:
            return SyncPlan(
                facts.name,
                problems=[
                    SyncProblem(
                        SyncProblemKind.BASE_HAS_CHANGES,
                        branch=base,
                        checkout=state.checkout,
                    ),
                ],
            )


def _planned(path: Path, planned: SyncPlan, *, run: Run) -> SyncResult:
    """Return what *planned* would do, as a dry run reports it, changing nothing."""
    try:
        others = other_worktrees(
            path,
            kept_because=_kept_because(planned.worktrees),
            run=run,
        )
    except GitStepError as error:
        return SyncResult(planned.name, planned, problems=[error])
    return SyncResult(
        planned.name,
        planned,
        steps=planned.steps,
        worktrees_pruned=agentworktrees.plan_worktree_prune(planned.worktrees),
        branches_pruned=[prune.Pruned(deletion) for deletion in planned.deletions],
        worktrees=others,
        problems=[*planned.problems],
    )


def tidy(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    planned: SyncPlan,
    *,
    run: Run = capture,
) -> SyncResult:
    """
    Carry out *planned*'s steps but the install, in the checkout at *path*.

    Switches, fast-forwards and checks the default branch matches origin's, removes
    the agents' worktrees, then deletes the branches and prunes their remote-tracking
    refs. Returns the plan with what came of each step. A git or GitHub step that
    fails ends the run as a problem of the result.
    """
    moved, failed = _carry_out_steps(
        path,
        planned,
        [step for step in planned.steps if step.kind != SyncStepKind.INSTALLED],
        run=run,
    )
    if failed is not None:
        # The steps done stay in the result: a stash made is reported.
        return SyncResult(
            planned.name,
            planned,
            steps=[step for step, _ in moved],
            problems=[failed],
        )
    try:
        # Before the branches: git deletes none a worktree has checked out.
        removed = agentworktrees.remove_worktrees(
            path,
            agentworktrees.plan_worktree_prune(planned.worktrees),
            run=run,
        )
        pruned = [
            prune.delete_merged(github, repository.repository, deletion, path, run=run)
            for deletion in planned.deletions
        ]
        if planned.deletions:
            local.git(path, "fetch", "-q", "--prune", "origin", run=run)
        return SyncResult(
            planned.name,
            planned,
            steps=[step for step, _ in moved],
            worktrees_pruned=removed,
            branches_pruned=pruned,
            worktrees=other_worktrees(
                path,
                kept_because=_kept_because(planned.worktrees),
                run=run,
            ),
            problems=[
                *planned.problems,
                *(problem for _, problems in moved for problem in problems),
            ],
        )
    except (GitStepError, GitHubError) as error:
        return SyncResult(planned.name, planned, problems=[error])


def _kept_because(
    decisions: list[agentworktrees.WorktreeDecision],
) -> dict[Path, agentworktrees.WorktreeDecision]:
    return {
        decision.worktree.path: decision
        for decision in decisions
        if not decision.remove
    }


def _carry_out_steps(
    path: Path,
    planned: SyncPlan,
    steps: list[SyncStep],
    *,
    run: Run,
) -> tuple[list[tuple[SyncStep, list[SyncProblem]]], GitStepError | None]:
    """Carry out *steps* in turn until one fails; return those done, and the error."""
    match steps:
        case [step, *rest]:
            try:
                done = _carry_out_step(path, planned, step, run=run)
            except GitStepError as error:
                return [], error
            later, failed = _carry_out_steps(path, planned, rest, run=run)
            return [done, *later], failed
        case _:
            return [], None


def _carry_out_step(
    path: Path,
    planned: SyncPlan,
    step: SyncStep,
    *,
    run: Run,
) -> tuple[SyncStep, list[SyncProblem]]:
    """Carry out a stash, a switch or a fast-forward; return it with its problems."""
    match step.kind:
        case SyncStepKind.STASHED:
            local.git(
                path,
                "stash",
                "push",
                "--include-untracked",
                "-m",
                step.message,
                run=run,
            )
            return step, []
        case SyncStepKind.SWITCHED:
            local.git(path, "switch", "-q", step.branch, run=run)
            return step, []
        case SyncStepKind.FAST_FORWARDED if planned.fast_forward is not None:
            worktree.carry_out_fast_forward(path, planned.fast_forward, run=run)
            return step, _check_matches_origin(path, step.branch, run=run)
        case _:
            raise UnplannedStepError(step)


class UnplannedStepError(RuntimeError):
    """A plan holds a step tidy does not carry out: a bug in the planning."""

    def __init__(self, step: SyncStep) -> None:
        """Build the error from the step."""
        super().__init__(step.kind)
        self.step = step


def install_tools(path: Path, *, run: Run) -> SyncResult:
    """
    Run `mise install`, then `mise deps install`, in the checkout at *path*.

    The first step to fail stops the second, as a problem of the result.
    """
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
    return SyncResult(
        path.name,
        steps=[SyncStep(SyncStepKind.INSTALLED, commands=MISE_STEPS)],
    )


def _check_matches_origin(path: Path, base: str, *, run: Run) -> list[SyncProblem]:
    ours = local.git(path, "rev-parse", f"refs/heads/{base}", run=run).strip()
    theirs = local.git(path, "rev-parse", f"refs/remotes/origin/{base}", run=run)
    if ours == theirs.strip():
        return []
    return [SyncProblem(SyncProblemKind.DIFFERS_FROM_ORIGIN, branch=base)]


def other_worktrees(
    path: Path,
    *,
    kept_because: Mapping[Path, agentworktrees.WorktreeDecision] | None = None,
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
    reasons: Mapping[Path, agentworktrees.WorktreeDecision],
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
