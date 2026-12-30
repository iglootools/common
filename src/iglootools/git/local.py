"""Tidy the local checkout after a pull request merges."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path
from typing import override

from iglootools.process import Run, capture
from iglootools.versions import CommitSha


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


def local_branches(root: Path, *, run: Run = capture) -> list[str]:
    """List the branches in the checkout at *root*."""
    result = run(
        ["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"],
        root,
    )
    return [line for line in result.stdout.splitlines() if line]


class GitStepFailureKind(StrEnum):
    """
    How a git step failed.

    A command exited non-zero, or something else switched the checkout to another
    branch while the step was working on its own.
    """

    COMMAND_FAILED = auto()
    SWITCHED_BRANCH = auto()


class GitStepError(RuntimeError):
    """
    A failed command with its own message as *output*, or a switch.

    For a switch, *branch* is the branch the step works on and *current* the one the
    checkout is on instead, empty for a detached HEAD.
    """

    def __init__(
        self,
        kind: GitStepFailureKind,
        command: Sequence[str] = (),
        output: str = "",
        *,
        branch: str = "",
        current: str = "",
    ) -> None:
        """Build the error from its kind and the fields that kind uses."""
        super().__init__(kind)
        self.kind = kind
        self.command = tuple(command)
        self.output = output
        self.branch = branch
        self.current = current

    @override
    def __str__(self) -> str:
        """Return a plain fallback for logs and tracebacks; the CLI words the error."""
        return (
            f"{self.kind}: command={list(self.command)!r} output={self.output!r}"
            f" branch={self.branch!r} current={self.current!r}"
        )


def git(root: Path, *args: str, run: Run = capture) -> str:
    """Run `git <args>` in *root*, returning its output, or raise with git's message."""
    result = run(["git", *args], root)
    if result.returncode != 0:
        raise GitStepError(
            GitStepFailureKind.COMMAND_FAILED,
            ["git", *args],
            result.stderr.strip(),
        )
    return result.stdout


def checkout_of(root: Path, branch: str, *, run: Run = capture) -> Path | None:
    """Return the worktree of *root*'s repository that has *branch* checked out."""
    entries = git(root, "worktree", "list", "--porcelain", run=run).split("\n\n")
    return next(
        (
            Path(lines[0].removeprefix("worktree "))
            for lines in map(str.splitlines, entries)
            if f"branch refs/heads/{branch}" in lines
        ),
        None,
    )


def worktrees(root: Path, *, run: Run = capture) -> list[Path]:
    """
    List the checkouts of *root*'s repository: the main one, then the linked ones.

    Leaves out a bare repository, and a worktree whose directory is gone. Raises
    GitStepError when git cannot list them.
    """
    entries = git(root, "worktree", "list", "--porcelain", run=run).split("\n\n")
    return [
        path
        for lines in map(str.splitlines, entries)
        if lines and "bare" not in lines
        for path in (Path(lines[0].removeprefix("worktree ")),)
        if path.is_dir()
    ]


def sync(root: Path, base: str, *, run: Run = capture) -> None:
    """Switch to *base* and bring it up to date with the remote, fast-forward only."""
    for command in update_commands(base):
        git(root, *command[1:], run=run)


def has_local_branch(root: Path, branch: str, *, run: Run = capture) -> bool:
    """Tell whether the checkout at *root* has a local *branch*."""
    return (
        run(
            ["git", "show-ref", "-q", "--verify", f"refs/heads/{branch}"],
            root,
        ).returncode
        == 0
    )


def resolve_pushed_head(
    root: Path,
    branch: str,
    *,
    run: Run = capture,
) -> CommitSha | None:
    """
    Return the commit the checkout at *root* last saw on origin's *branch*, if any.

    That is the remote-tracking ref, which a push or a fetch moves, so it names what was
    just pushed without asking GitHub, whose answer can lag the push.
    """
    result = run(
        ["git", "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}"],
        root,
    )
    return CommitSha(result.stdout.strip()) if result.returncode == 0 else None


def has_remote_branch(root: Path, branch: str, *, run: Run = capture) -> bool:
    """Tell whether origin has *branch*; raises GitStepError when it cannot be asked."""
    return bool(git(root, "ls-remote", "--heads", "origin", branch, run=run).strip())


def commit_and_push(
    root: Path,
    paths: list[str],
    message: str,
    branch: str,
    *,
    run: Run = capture,
) -> None:
    """
    Commit *paths* with *message* on *branch*, if they changed, and push it to origin.

    Refuses when the checkout is no longer on *branch*: another process sharing the
    checkout, such as an editor or an agent working there, can switch it while a long
    step runs, and the commit would then land on that other branch while *branch* is
    pushed without it. Raises GitStepError with git's message when a step fails.
    """
    current = git(root, "branch", "--show-current", run=run).strip()
    if current != branch:
        raise GitStepError(
            GitStepFailureKind.SWITCHED_BRANCH,
            branch=branch,
            current=current,
        )
    git(root, "add", "--", *paths, run=run)
    if run(["git", "diff", "--cached", "--quiet"], root).returncode != 0:
        git(root, "commit", "-q", "-m", message, run=run)
    git(root, "push", "-q", "-u", "origin", branch, run=run)


def count_ahead(root: Path, default_branch: str, commit: str, *, run: Run) -> int:
    """Count the commits *commit* has that origin's *default_branch* lacks."""
    since = f"refs/remotes/origin/{default_branch}"
    return int(git(root, "rev-list", "--count", f"{since}..{commit}", run=run))
