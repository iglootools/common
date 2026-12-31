"""
Open a pull request for a pushed branch, and land it: merge, then tidy up.

For a command that worked in a temporary worktree, such as adopting or releasing: the
checkout it ran from belongs to whoever works in it, so landing never switches it. What
works in the checkout itself, as ship does, tidies that with git.tidying instead.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.pullrequests import merge, pulls, watch
from iglootools.pullrequests.events import Opened
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git import local, tidying, worktree, worktreelist


def propose(
    github: GitHub,
    repository: Repository,
    *,
    head: str,
    base: str,
    title: str,
    body: str,
    report: Callable[[Opened], None],
) -> int:
    """Open a pull request from *head* into *base*, report it, and return its number."""
    number = pulls.open_pull(
        github,
        repository,
        head=head,
        base=base,
        title=title,
        body=body,
    )
    report(Opened(repository, number))
    return number


@dataclass(frozen=True)
class Landed:
    """
    How merging ended, and what became of the default branch if it merged.

    *fast_forward* is None when the pull request did not merge, or fast-forwarding was
    not asked for.
    """

    merge: merge.Outcome
    fast_forward: worktree.FastForward | local.GitStepError | None = None


def land(
    root: Path,
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    branch: str,
    base: str,
    skip_fast_forward: bool,
    report: Callable[[watch.Waiting], None],
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run = capture,
) -> Landed:
    """
    Merge pull request *number*, of *branch* into *base*, once green, then tidy up.

    Raises GitHubError when GitHub refuses, and GitStepError when git cannot say which
    checkout has *branch*.
    """
    outcome = merge.merge_when_green(
        github,
        repository,
        number,
        sleep=sleep,
        now=now,
        report=report,
    )
    if not outcome.merged:
        return Landed(outcome)
    return Landed(
        outcome,
        tidy_after_merge(
            root,
            branch,
            base,
            branch_deleted=outcome.branch_deleted,
            skip_fast_forward=skip_fast_forward,
            run=run,
        ),
    )


def tidy_after_merge(
    root: Path,
    branch: str,
    base: str,
    *,
    branch_deleted: bool,
    skip_fast_forward: bool,
    run: Run = capture,
) -> worktree.FastForward | local.GitStepError | None:
    """
    Tidy the checkout at *root* once the pull request merged; return what became of it.

    Deletes the local *branch* when GitHub's copy was deleted, unless a checkout someone
    switched to *branch* keeps it, since cleaning up would switch that checkout; *base*
    is fast-forwarded where safe unless *skip_fast_forward*. Returns what that did,
    as fast_forward_where_safe does, or None when it was not tried.
    """
    kept_by = worktreelist.checkout_of(root, branch, run=run)
    if branch_deleted and kept_by is None:
        tidying.clean_local(root, branch, base, run=run)
    if skip_fast_forward:
        return None
    return worktree.fast_forward_where_safe(root, base, run=run)
