import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from iglootools.git import local
from tests.conftest import commit, git


class FakeGit:
    def __init__(
        self,
        current: str,
        *,
        has_branch: bool = True,
        delete_status: int = 0,
    ) -> None:
        self.current = current
        self.has_branch = has_branch
        self.delete_status = delete_status
        self.commands: list[list[str]] = []

    def __call__(
        self,
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        match list(command):
            case ["git", "branch", "--show-current"]:
                return subprocess.CompletedProcess(command, 0, f"{self.current}\n", "")
            case ["git", "worktree", "list", "--porcelain"]:
                return subprocess.CompletedProcess(
                    command,
                    0,
                    "worktree /repo\nHEAD abc\nbranch refs/heads/docs/x\n",
                    "",
                )
            case ["git", "show-ref", *_]:
                return subprocess.CompletedProcess(
                    command,
                    0 if self.has_branch else 1,
                    "",
                    "",
                )
            case ["git", "branch", "-q", "-d", _]:
                return subprocess.CompletedProcess(
                    command,
                    self.delete_status,
                    "",
                    "error: not fully merged",
                )
            case _:
                return subprocess.CompletedProcess(command, 0, "", "")


def test_leaves_the_merged_branch_for_an_updated_base_then_deletes_it(
    tmp_path: Path,
) -> None:
    git = FakeGit(current="docs/x")
    cleanup = local.clean_local(tmp_path, "docs/x", "main", run=git)
    assert cleanup == local.LocalCleanup(left=local.LeaveAction.SWITCHED, deleted=True)
    assert git.commands[2:6] == [
        ["git", "switch", "-q", "main"],
        ["git", "fetch", "-q", "origin", "main"],
        ["git", "merge", "-q", "--ff-only", "origin/main"],
        ["git", "show-ref", "-q", "--verify", "refs/heads/docs/x"],
    ]


def test_a_branch_with_unmerged_commits_is_kept_and_reported(tmp_path: Path) -> None:
    cleanup = local.clean_local(
        tmp_path,
        "docs/x",
        "main",
        run=FakeGit(current="main", delete_status=1),
    )
    assert not cleanup.deleted
    assert "not fully merged" in cleanup.stderr


def test_a_branch_never_checked_out_needs_nothing(tmp_path: Path) -> None:
    cleanup = local.clean_local(
        tmp_path,
        "docs/x",
        "main",
        run=FakeGit(current="main", has_branch=False),
    )
    assert cleanup == local.LocalCleanup(
        left=local.LeaveAction.NOT_ON_BRANCH,
        deleted=False,
    )


def test_the_base_is_updated_from_its_remote_tracking_ref_not_fetch_head() -> None:
    # git pull reads .git/FETCH_HEAD, which a concurrent fetch can leave naming the
    # branch twice; a fast-forward from origin/<base> does not depend on it.
    commands = local.update_commands("main")
    assert ["git", "merge", "-q", "--ff-only", "origin/main"] in commands
    assert not [command for command in commands if "pull" in command]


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


def _merge_on_origin(clone: Path, branch: str) -> None:
    """Merge origin's *branch* into its main from a second clone, as GitHub would."""
    other = clone.parent / "other"
    git(clone.parent, "clone", "-q", str(clone.parent / "origin.git"), str(other))
    git(
        other,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "merge",
        "-q",
        "--no-ff",
        "-m",
        "merge",
        f"origin/{branch}",
    )
    git(other, "push", "-q", "origin", "main")


def _worktree_on(clone: Path, branch: str) -> Path:
    """Add a worktree of *clone* on a new *branch*, with one commit pushed."""
    path = clone.parent / "worktree"
    git(clone, "worktree", "add", "-q", "-b", branch, str(path), "origin/main")
    commit(path, "change")
    git(path, "push", "-q", "-u", "origin", branch)
    return path


class TestCleanLocalInAWorktree:
    def test_a_worktree_whose_base_another_checkout_has_is_detached_at_origin(
        self,
        clone: Path,
    ) -> None:
        path = _worktree_on(clone, "docs/x")
        _merge_on_origin(clone, "docs/x")
        cleanup = local.clean_local(path, "docs/x", "main")
        assert cleanup.left == local.LeaveAction.DETACHED
        assert cleanup.deleted
        assert cleanup.stderr == ""
        assert cleanup.base_checkout is not None
        assert cleanup.base_checkout.resolve() == clone.resolve()
        assert git(path, "rev-parse", "HEAD") == git(path, "rev-parse", "origin/main")
        assert not git(path, "branch", "--list", "docs/x")

    def test_a_worktree_with_unmerged_commits_keeps_its_branch(
        self,
        clone: Path,
    ) -> None:
        path = _worktree_on(clone, "docs/x")
        commit(path, "never pushed")
        _merge_on_origin(clone, "docs/x")
        cleanup = local.clean_local(path, "docs/x", "main")
        assert cleanup.left == local.LeaveAction.DETACHED
        assert not cleanup.deleted
        assert "not fully merged" in cleanup.stderr


def test_worktrees_are_every_checkout_still_there(clone: Path) -> None:
    kept, gone = (clone.parent / name for name in ("kept", "gone"))
    for path in (kept, gone):
        git(clone, "worktree", "add", "-q", "--detach", str(path))
    shutil.rmtree(gone)
    assert [path.resolve() for path in local.worktrees(clone)] == [
        clone.resolve(),
        kept.resolve(),
    ]
