"""Read `git worktree list`: the worktrees of a repository, and what each has."""

from dataclasses import dataclass
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.tools.git.local import git


@dataclass(frozen=True)
class Worktree:
    """
    A worktree as git records it, whose directory may be gone.

    *head* is the commit it is at, empty for a bare repository, and *branch* the branch
    it has checked out, empty for a detached HEAD.
    """

    path: Path
    head: str
    branch: str
    bare: bool
    locked: bool
    prunable: bool
    """Whether `git worktree prune` would forget it: its directory is gone."""


def parse_worktrees(porcelain: str) -> list[Worktree]:
    """Return the worktrees git's porcelain listing names, the main one first."""
    return [
        _parse_worktree(lines)
        for lines in map(str.splitlines, porcelain.split("\n\n"))
        if lines
    ]


def _parse_worktree(lines: list[str]) -> Worktree:
    """Read one entry: a line per attribute, its name then, for some, its value."""
    attributes = {
        name: value for name, _, value in (line.partition(" ") for line in lines)
    }
    return Worktree(
        path=Path(attributes["worktree"]),
        head=attributes.get("HEAD", ""),
        branch=attributes.get("branch", "").removeprefix("refs/heads/"),
        bare="bare" in attributes,
        locked="locked" in attributes,
        prunable="prunable" in attributes,
    )


def list_worktrees(root: Path, *, run: Run = capture) -> list[Worktree]:
    """
    List every worktree git records for *root*'s repository, the main one first.

    Raises GitStepError when git cannot list them.
    """
    return parse_worktrees(git(root, "worktree", "list", "--porcelain", run=run))


def checkout_of(root: Path, branch: str, *, run: Run = capture) -> Path | None:
    """Return the worktree of *root*'s repository that has *branch* checked out."""
    return next(
        (
            found.path
            for found in list_worktrees(root, run=run)
            if found.branch == branch
        ),
        None,
    )


def worktrees(root: Path, *, run: Run = capture) -> list[Path]:
    """
    List the checkouts of *root*'s repository: the main one, then the linked ones.

    Leaves out a bare repository, and a worktree whose directory is gone. Raises
    GitStepError when git cannot list them.
    """
    return [
        found.path
        for found in list_worktrees(root, run=run)
        if not found.bare and found.path.is_dir()
    ]
