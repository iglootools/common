import shutil
from pathlib import Path

from iglootools.tools.git import worktreelist
from iglootools.tools.git.worktreelist import Worktree, parse_worktrees
from tests.conftest import git

LISTED = """\
worktree /work/project.git
bare

worktree /work/on a branch
HEAD 1111111111111111111111111111111111111111
branch refs/heads/feat/one

worktree /work/detached
HEAD 2222222222222222222222222222222222222222
detached
locked

worktree /work/gone
HEAD 3333333333333333333333333333333333333333
branch refs/heads/two
locked an agent is running
prunable gitdir file points to non-existent location

"""


def test_each_worktree_is_read_with_what_git_says_of_it() -> None:
    assert parse_worktrees(LISTED) == [
        Worktree(
            Path("/work/project.git"),
            head="",
            branch="",
            bare=True,
            locked=False,
            prunable=False,
        ),
        Worktree(
            Path("/work/on a branch"),
            head="1" * 40,
            branch="feat/one",
            bare=False,
            locked=False,
            prunable=False,
        ),
        Worktree(
            Path("/work/detached"),
            head="2" * 40,
            branch="",
            bare=False,
            locked=True,
            prunable=False,
        ),
        Worktree(
            Path("/work/gone"),
            head="3" * 40,
            branch="two",
            bare=False,
            locked=True,
            prunable=True,
        ),
    ]


def test_no_output_lists_no_worktree() -> None:
    assert parse_worktrees("") == []


def test_worktrees_are_every_checkout_still_there(clone: Path) -> None:
    kept, gone = (clone.parent / name for name in ("kept", "gone"))
    for path in (kept, gone):
        git(clone, "worktree", "add", "-q", "--detach", str(path))
    shutil.rmtree(gone)
    assert [path.resolve() for path in worktreelist.worktrees(clone)] == [
        clone.resolve(),
        kept.resolve(),
    ]
