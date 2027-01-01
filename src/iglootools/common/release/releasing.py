"""Run a release: the bump merged once green, then the tags."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from iglootools.common.release.bumping import push_bump
from iglootools.common.release.events import Report
from iglootools.common.release.plan import Plan, Stage, bump_branch
from iglootools.common.release.tagging import tag_release
from iglootools.commonpins.commonreleases import COMMON
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import Version
from iglootools.pullrequests import landing, merge, pulls
from iglootools.pullrequests.events import Opened, Pushed
from iglootools.pullrequests.merge import Outcome as MergeOutcome
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git import local, worktree


class WrongRepositoryError(ValueError):
    """A release was started in a repository other than iglootools/common."""

    def __init__(self, repository: Repository) -> None:
        """Build the error from the repository the release was started in."""
        super().__init__(repository.slug)
        self.repository = repository


@dataclass(frozen=True)
class Outcome:
    """
    Whether a release completed, and its bump's pull request.

    *merge* is how merging the bump ended, when there was one to merge: why the release
    stopped, when it did not complete. *fast_forward* is what became of the checkout's
    default branch, *base*, once the release completed.
    """

    pull_number: int | None
    released: bool
    merge: MergeOutcome | None = None
    base: str = ""
    fast_forward: worktree.FastForward | local.GitStepError | None = None


def release(
    root: Path,
    github: GitHub,
    repository: Repository,
    version: Version,
    found: Plan,
    *,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> Outcome:
    """
    Run *found*'s stages: bump and merge once green, then tag both ways.

    A bump whose pull request is open already is waited for, not made again.

    Works in temporary worktrees of the checkout at *root*, which is never switched.
    Once the release is tagged, deletes the bump's local branch, unless a checkout has
    it, and fast-forwards the checkout's default branch where that is safe.
    """
    if repository != COMMON:
        raise WrongRepositoryError(repository)
    base = pulls.default_branch(github, repository)
    number: int | None = None
    merged: merge.Outcome | None = None
    if Stage.BUMP in found.stages:
        branch = bump_branch(version)
        number = found.pull_number
        if number is None:
            push_bump(root, base, version, run=run, make_dir_fn=make_dir_fn)
            report(Pushed(branch))
            number = landing.propose(
                github,
                repository,
                head=branch,
                base=base,
                title=f"chore: release {version}",
                body=f"Release {version}.",
                report=report,
            )
        else:
            report(Opened(repository, number, resumed=True))
        # The default branch is fast-forwarded last, once the tags are made.
        merged = landing.land(
            root,
            github,
            repository,
            number,
            branch=branch,
            base=base,
            skip_fast_forward=True,
            report=report,
            sleep=sleep,
            now=now,
            run=run,
        ).merge
        if not merged.merged:
            return Outcome(number, released=False, merge=merged)
    tag_release(
        root,
        base,
        version,
        found.stages,
        report=report,
        run=run,
        make_dir_fn=make_dir_fn,
    )
    return Outcome(
        number,
        released=True,
        merge=merged,
        base=base,
        fast_forward=worktree.fast_forward_where_safe(root, base, run=run),
    )
