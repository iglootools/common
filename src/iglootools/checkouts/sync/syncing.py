"""Sync or prune one checkout: read it, decide, then carry the plan out."""

from dataclasses import dataclass, replace
from pathlib import Path

from iglootools.checkouts.otherworktrees import (
    other_worktrees,
    reasons_kept,
)
from iglootools.checkouts.sync.carryout import install_tools, tidy
from iglootools.checkouts.sync.commonpins import check_common_pins
from iglootools.checkouts.sync.facts import pins_tools, read_facts
from iglootools.checkouts.sync.model import (
    SyncPlan,
    SyncResult,
    SyncStepKind,
)
from iglootools.checkouts.sync.plan import install_steps, plan_sync
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import Version
from iglootools.pullrequests import prune
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.tools.git import agentworktrees
from iglootools.tools.git.local import GitStepError
from iglootools.workspace.clone import fetch_origin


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
            steps=install_steps(
                install=mode.install,
                has_mise_toml=pins_tools(path),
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


def _planned(path: Path, planned: SyncPlan, *, run: Run) -> SyncResult:
    """Return what *planned* would do, as a dry run reports it, changing nothing."""
    try:
        others = other_worktrees(
            path,
            kept_because=reasons_kept(planned.worktrees),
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
