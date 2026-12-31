"""Leave a merged branch for an up-to-date default branch, and delete it."""

from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.git.local import GitStepError, git
from iglootools.tools.git.worktreelist import checkout_of


class LeaveAction(StrEnum):
    """How tidying the checkout left the merged branch."""

    NOT_ON_BRANCH = auto()
    SWITCHED = auto()
    DETACHED = auto()
    FAILED = auto()


@dataclass(frozen=True)
class LocalCleanup:
    """
    What tidying the checkout did, and git's own message for what it could not do.

    *stderr* is what git printed when it refused to leave the branch (*left* is
    FAILED) or to delete it (*deleted* is False); empty otherwise. *base_checkout* is
    the other worktree that has the base checked out, set when the checkout was
    detached at origin's base because of it.
    """

    left: LeaveAction
    deleted: bool
    stderr: str = ""
    base_checkout: Path | None = None


def update_commands(base: str) -> list[list[str]]:
    """
    Switch to *base* and fast-forward it to the remote, without `git pull`.

    `git pull` merges whatever .git/FETCH_HEAD lists, and that file has no lock: a fetch
    running at the same moment, such as an editor's background fetch, can leave it
    naming the branch twice, and the pull then refuses ("Cannot fast-forward to multiple
    branches"). Fetching the one branch and fast-forwarding from its remote-tracking
    ref, which git updates under a lock, does not depend on that file.
    """
    return [
        ["git", "switch", "-q", base],
        ["git", "fetch", "-q", "origin", base],
        ["git", "merge", "-q", "--ff-only", f"origin/{base}"],
    ]


def detach_commands(base: str) -> list[list[str]]:
    """
    Detach the checkout at origin's *base*, fetched first.

    For a linked worktree whose base another worktree has checked out: git checks a
    branch out in one worktree at a time, so switching to *base* there fails.
    """
    return [
        ["git", "fetch", "-q", "origin", base],
        ["git", "switch", "-q", "--detach", f"origin/{base}"],
    ]


def clean_local(
    root: Path,
    branch: str,
    base: str,
    *,
    run: Run = capture,
) -> LocalCleanup:
    """
    Leave *branch* for an up-to-date *base*, then delete *branch* and stale remote refs.

    When another worktree has *base* checked out, the checkout is detached at origin's
    *base* instead, and that worktree is left for the caller to fast-forward. Never
    raises: what git refused is the result's *stderr*.

    `git branch -d`, not `-D`: git refuses to delete a branch whose commits the updated
    base does not contain, which catches a local commit that never reached the pull
    request.
    """
    try:
        left, base_checkout = _leave_branch(root, branch, base, run=run)
    except GitStepError as error:
        return LocalCleanup(
            left=LeaveAction.FAILED,
            deleted=False,
            stderr=error.output,
        )
    exists = run(["git", "show-ref", "-q", "--verify", f"refs/heads/{branch}"], root)
    deleted = False
    stderr = ""
    if exists.returncode == 0:
        result = run(["git", "branch", "-q", "-d", branch], root)
        deleted = result.returncode == 0
        stderr = "" if deleted else result.stderr.strip()
    run(["git", "fetch", "-q", "--prune"], root)
    return LocalCleanup(
        left=left,
        deleted=deleted,
        stderr=stderr,
        base_checkout=base_checkout,
    )


def _leave_branch(
    root: Path,
    branch: str,
    base: str,
    *,
    run: Run,
) -> tuple[LeaveAction, Path | None]:
    if git(root, "branch", "--show-current", run=run).strip() != branch:
        return LeaveAction.NOT_ON_BRANCH, None
    # This checkout has *branch*, so a checkout that has *base* is another worktree.
    base_checkout = checkout_of(root, base, run=run)
    left, commands = (
        (LeaveAction.SWITCHED, update_commands(base))
        if base_checkout is None
        else (LeaveAction.DETACHED, detach_commands(base))
    )
    for command in commands:
        git(root, *command[1:], run=run)
    return left, base_checkout
