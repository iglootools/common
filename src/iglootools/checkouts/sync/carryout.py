"""Carry out what sync planned, one step after another."""

from dataclasses import replace
from pathlib import Path

from iglootools.checkouts import prune
from iglootools.checkouts.otherworktrees import other_worktrees, reasons_kept
from iglootools.checkouts.sync.model import (
    MISE_STEPS,
    SyncFailure,
    SyncPlan,
    SyncProblem,
    SyncProblemKind,
    SyncResult,
    SyncStep,
    SyncStepKind,
)
from iglootools.foundation.process import Run, capture
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.tools.git import agentworktrees, local, worktree
from iglootools.tools.git.local import GitStepError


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
    fails ends the run as a problem of the result, which keeps the steps done: a stash
    made is reported.
    """
    moved, failed = _carry_out_steps(
        path,
        planned,
        [step for step in planned.steps if step.kind != SyncStepKind.INSTALLED],
        run=run,
    )
    done = SyncResult(
        planned.name,
        planned,
        steps=[step for step, _ in moved],
        problems=[
            *planned.problems,
            *(problem for _, problems in moved for problem in problems),
        ],
    )
    return (
        _prune(path, repository, github, done, planned, run=run)
        if failed is None
        else _stopped(done, failed)
    )


def _stopped(done: SyncResult, failure: SyncFailure) -> SyncResult:
    """Return *done* with the *failure* that ended the run."""
    return replace(done, problems=[*done.problems, failure])


def _prune(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    done: SyncResult,
    planned: SyncPlan,
    *,
    run: Run,
) -> SyncResult:
    """Remove the worktrees and branches *planned* lets go; add them to *done*."""
    try:
        # Before the branches: git deletes none a worktree has checked out.
        removed = agentworktrees.remove_worktrees(
            path,
            agentworktrees.plan_worktree_prune(planned.worktrees),
            run=run,
        )
    except GitStepError as error:
        return _stopped(done, error)
    pruned, failed = _delete_branches(
        path,
        repository,
        github,
        planned.deletions,
        run=run,
    )
    done = replace(done, worktrees_pruned=removed, branches_pruned=pruned)
    if failed is not None:
        return _stopped(done, failed)
    try:
        if planned.deletions:
            local.git(path, "fetch", "-q", "--prune", "origin", run=run)
        return replace(
            done,
            worktrees=other_worktrees(
                path,
                kept_because=reasons_kept(planned.worktrees),
                run=run,
            ),
        )
    except GitStepError as error:
        return _stopped(done, error)


def _delete_branches(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    deletions: list[prune.Deletion],
    *,
    run: Run,
) -> tuple[list[prune.Pruned], GitHubError | None]:
    """Delete in turn until GitHub refuses one; return those done, and the error."""
    match deletions:
        case [deletion, *rest]:
            try:
                done = prune.delete_merged(
                    github,
                    repository.repository,
                    deletion,
                    path,
                    run=run,
                )
            except GitHubError as error:
                return [], error
            later, failed = _delete_branches(path, repository, github, rest, run=run)
            return [done, *later], failed
        case _:
            return [], None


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
