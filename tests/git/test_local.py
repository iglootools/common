import shutil
import subprocess
from pathlib import Path

import pytest

from iglootools.git import local
from tests.conftest import git
from tests.git.conftest import FakeGit


def test_a_commit_on_the_expected_branch_is_pushed(tmp_path: Path) -> None:
    git = FakeGit(current="chore/release-1.0.0")
    local.commit_and_push(tmp_path, ["a"], "msg", "chore/release-1.0.0", run=git)
    assert ["git", "push", "-q", "-u", "origin", "chore/release-1.0.0"] in git.commands


@pytest.mark.parametrize("current", ["chore/nuxt", ""])
def test_a_checkout_on_another_branch_is_neither_committed_nor_pushed(
    tmp_path: Path,
    current: str,
) -> None:
    git = FakeGit(current=current)
    with pytest.raises(local.GitStepError) as raised:
        local.commit_and_push(tmp_path, ["a"], "msg", "chore/release-1.0.0", run=git)
    assert raised.value.kind == local.GitStepFailureKind.SWITCHED_BRANCH
    assert raised.value.current == current
    assert git.commands == [["git", "branch", "--show-current"]]


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def test_the_pushed_head_is_the_remote_tracking_ref(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(
        tmp_path,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "c",
    )
    head = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "update-ref", "refs/remotes/origin/docs/x", head)
    assert local.resolve_pushed_head(tmp_path, "docs/x") == head


def test_a_branch_never_pushed_has_no_pushed_head(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    assert local.resolve_pushed_head(tmp_path, "docs/x") is None


def test_worktrees_are_every_checkout_still_there(clone: Path) -> None:
    kept, gone = (clone.parent / name for name in ("kept", "gone"))
    for path in (kept, gone):
        git(clone, "worktree", "add", "-q", "--detach", str(path))
    shutil.rmtree(gone)
    assert [path.resolve() for path in local.worktrees(clone)] == [
        clone.resolve(),
        kept.resolve(),
    ]
