"""
Work on a branch in a temporary worktree, leaving the project's own checkout alone.

A worktree shares the repository's objects and refs but has its own files and HEAD, so a
command can branch, commit and push in it while an editor or another session goes on
working in the checkout, on whatever branch, with whatever changes it has.
"""

import shutil
import tempfile
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.git import local, worktreelist

type MakeDirFn = Callable[[str], Path]
"""Creates a new, empty directory whose name starts with the given prefix."""


def make_temporary_dir(prefix: str) -> Path:
    """Create an empty directory under the system's temporary directory."""
    return Path(tempfile.mkdtemp(prefix=prefix))


@contextmanager
def temporary_worktree(
    root: Path,
    start: str,
    *,
    name: str,
    keep_on_failure: bool,
    run: Run = capture,
    make_dir_fn: MakeDirFn = make_temporary_dir,
) -> Generator[Path]:
    """
    Check *start* out, detached, in a new worktree of *root*, and remove it on exit.

    The directory is named iglootools-<name>-<random>. When the body raises and
    *keep_on_failure* is set, the worktree stays, for the caller to say where. Raises
    GitStepError when git cannot add the worktree.
    """
    path = make_dir_fn(f"iglootools-{name}-")
    try:
        local.git(root, "worktree", "add", "-q", "--detach", str(path), start, run=run)
    except local.GitStepError:
        shutil.rmtree(path, ignore_errors=True)
        raise
    try:
        yield path
    except BaseException:
        if not keep_on_failure:
            remove(root, path, run=run)
        raise
    remove(root, path, run=run)


@contextmanager
def worktree_at_base(
    root: Path,
    base: str,
    *,
    name: str,
    keep_on_failure: bool = False,
    run: Run = capture,
    make_dir_fn: MakeDirFn = make_temporary_dir,
) -> Generator[Path]:
    """
    Fetch *base*, and check origin's out in a temporary worktree of *root*.

    What temporary_worktree gives, for work that starts from the default branch as it is
    on GitHub. Raises GitStepError when the fetch fails.
    """
    local.git(root, "fetch", "-q", "origin", base, run=run)
    with temporary_worktree(
        root,
        f"origin/{base}",
        name=name,
        keep_on_failure=keep_on_failure,
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        yield work


class Start(StrEnum):
    """Where work on a branch picks up: a new one, or the one an earlier run left."""

    NEW = auto()
    LOCAL = auto()
    REMOTE = auto()


def where_to_start(*, local_branch: bool, remote_branch: bool) -> Start:
    """Continue from the branch an earlier run left, the remote copy first."""
    if remote_branch:
        return Start.REMOTE
    if local_branch:
        return Start.LOCAL
    return Start.NEW


def read_start(root: Path, branch: str, *, run: Run = capture) -> Start:
    """
    Read where work on *branch* picks up, from the checkout at *root* and origin.

    Raises GitStepError when origin cannot be asked.
    """
    return where_to_start(
        local_branch=local.has_local_branch(root, branch, run=run),
        remote_branch=local.has_remote_branch(root, branch, run=run),
    )


def switch_to(root: Path, branch: str, start: Start, *, run: Run = capture) -> None:
    """Switch the checkout at *root* to *branch*, picked up from *start*."""
    match start:
        case Start.NEW:
            local.git(root, "switch", "-q", "-c", branch, run=run)
        case Start.LOCAL:
            local.git(root, "switch", "-q", branch, run=run)
        case Start.REMOTE:
            local.git(root, "fetch", "-q", "origin", branch, run=run)
            local.git(root, "switch", "-q", "-C", branch, f"origin/{branch}", run=run)


def remove(root: Path, path: Path, *, run: Run = capture) -> None:
    """
    Remove the worktree at *path*, uncommitted changes and all.

    When git cannot, deletes the directory and prunes git's record of it instead: the
    worktree only ever held what was already committed or can be regenerated.
    """
    if run(["git", "worktree", "remove", "--force", str(path)], root).returncode != 0:
        shutil.rmtree(path, ignore_errors=True)
        run(["git", "worktree", "prune"], root)


class FastForwardAction(StrEnum):
    """What fast-forwarding the default branch does, or why it leaves it alone."""

    UP_TO_DATE = auto()
    MOVE_REF = auto()
    MERGE = auto()
    DIVERGED = auto()
    HAS_CHANGES = auto()


def plan_fast_forward(
    *,
    up_to_date: bool,
    behind_only: bool,
    checked_out: bool,
    clean: bool,
) -> FastForwardAction:
    """
    Decide how to bring the local default branch up to the remote's, if it is safe.

    Never when the branch has commits the remote lacks, nor when the checkout it is in
    has changes: that is someone's work in progress. A branch no checkout has is moved
    by its ref alone; one that is checked out is merged, fast-forward only, so its files
    follow.
    """
    if up_to_date:
        return FastForwardAction.UP_TO_DATE
    if not behind_only:
        return FastForwardAction.DIVERGED
    if not checked_out:
        return FastForwardAction.MOVE_REF
    return FastForwardAction.MERGE if clean else FastForwardAction.HAS_CHANGES


@dataclass(frozen=True)
class FastForward:
    """What fast-forwarding did, and the checkout *base* is in, if any."""

    action: FastForwardAction
    checkout: Path | None = None


@dataclass(frozen=True)
class BaseState:
    """
    Where the local *base* stands against origin's, read before deciding.

    *ours* and *theirs* are the local and remote-tracking commits; *behind_only*
    whether ours is an ancestor of theirs; *checkout* the worktree that has *base*
    checked out, if any, and *clean* whether it has no changes.
    """

    base: str
    ours: str
    theirs: str
    behind_only: bool
    checkout: Path | None
    clean: bool


@dataclass(frozen=True)
class FastForwardPlan:
    """How to bring *state*'s base up to origin's: *action*, decided from *state*."""

    state: BaseState
    action: FastForwardAction


def read_base_state(root: Path, base: str, *, run: Run = capture) -> BaseState:
    """
    Read where the local *base* stands against origin's, changing nothing.

    Reads the remote-tracking branch as it stands: fetch first for a current answer.
    Raises GitStepError when a git step fails.
    """
    ours = local.git(root, "rev-parse", f"refs/heads/{base}", run=run).strip()
    theirs = local.git(
        root,
        "rev-parse",
        f"refs/remotes/origin/{base}",
        run=run,
    ).strip()
    checkout = worktreelist.checkout_of(root, base, run=run)
    return BaseState(
        base=base,
        ours=ours,
        theirs=theirs,
        behind_only=run(
            ["git", "merge-base", "--is-ancestor", ours, theirs],
            root,
        ).returncode
        == 0,
        checkout=checkout,
        clean=checkout is not None
        and not local.git(checkout, "status", "--porcelain", run=run),
    )


def plan_fast_forward_from(state: BaseState) -> FastForwardPlan:
    """Decide, as plan_fast_forward does, how to bring *state*'s base up to origin's."""
    return FastForwardPlan(
        state,
        plan_fast_forward(
            up_to_date=state.ours == state.theirs,
            behind_only=state.behind_only,
            checked_out=state.checkout is not None,
            clean=state.clean,
        ),
    )


def carry_out_fast_forward(
    root: Path,
    planned: FastForwardPlan,
    *,
    run: Run = capture,
) -> FastForward:
    """
    Move the base as *planned* decided, in the checkout at *root*; return what it did.

    Moves only the ref of a base no checkout has, and merges, fast-forward only, in
    the checkout that has it, so its files follow. Leaves it alone otherwise. Raises
    GitStepError when a git step fails.
    """
    state = planned.state
    match planned.action:
        case FastForwardAction.MOVE_REF:
            local.git(
                root,
                "update-ref",
                f"refs/heads/{state.base}",
                state.theirs,
                state.ours,
                run=run,
            )
        case FastForwardAction.MERGE if state.checkout is not None:
            local.git(state.checkout, "merge", "-q", "--ff-only", state.theirs, run=run)
        case _:
            pass  # up to date, or left alone for a reason the caller reports
    return FastForward(planned.action, state.checkout)


def fast_forward(root: Path, base: str, *, run: Run = capture) -> FastForward:
    """
    Fast-forward the local *base* to origin's, wherever it is checked out, if safe.

    Fetches *base* first. Leaves it alone, saying why, as plan_fast_forward decides.
    Raises GitStepError when a git step fails.
    """
    local.git(root, "fetch", "-q", "origin", base, run=run)
    planned = plan_fast_forward_from(read_base_state(root, base, run=run))
    return carry_out_fast_forward(root, planned, run=run)


def fast_forward_where_safe(
    root: Path,
    base: str,
    *,
    run: Run = capture,
) -> FastForward | local.GitStepError:
    """
    Fast-forward *base* where safe, as fast_forward does; return what happened.

    Never raises: a failed git step is returned, for the command that just merged into
    *base* to report, since the merge it follows already landed.
    """
    try:
        return fast_forward(root, base, run=run)
    except local.GitStepError as error:
        return error
