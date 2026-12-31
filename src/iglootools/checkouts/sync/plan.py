"""Decide what sync does to one checkout, from what was read of it."""

from dataclasses import dataclass, replace
from pathlib import Path

from iglootools.checkouts.sync.model import (
    MISE_STEPS,
    SyncPlan,
    SyncProblem,
    SyncProblemKind,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)
from iglootools.pullrequests import prune
from iglootools.tools.git import agentworktrees, worktree
from iglootools.tools.git.worktree import FastForwardAction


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
            *install_steps(install=install, has_mise_toml=facts.has_mise_toml),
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


def install_steps(*, install: bool, has_mise_toml: bool) -> list[SyncStep]:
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
