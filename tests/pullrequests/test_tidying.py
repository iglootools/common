from pathlib import Path

from iglootools.pullrequests import tidying
from tests.conftest import commit, git
from tests.tools.git.conftest import FakeGit


def test_leaves_the_merged_branch_for_an_updated_base_then_deletes_it(
    tmp_path: Path,
) -> None:
    git = FakeGit(current="docs/x")
    cleanup = tidying.clean_local(tmp_path, "docs/x", "main", run=git)
    assert cleanup == tidying.LocalCleanup(
        left=tidying.LeaveAction.SWITCHED,
        deleted=True,
    )
    assert git.commands[2:6] == [
        ["git", "switch", "-q", "main"],
        ["git", "fetch", "-q", "origin", "main"],
        ["git", "merge", "-q", "--ff-only", "origin/main"],
        ["git", "show-ref", "-q", "--verify", "refs/heads/docs/x"],
    ]


def test_a_branch_with_unmerged_commits_is_kept_and_reported(tmp_path: Path) -> None:
    cleanup = tidying.clean_local(
        tmp_path,
        "docs/x",
        "main",
        run=FakeGit(current="main", delete_status=1),
    )
    assert not cleanup.deleted
    assert "not fully merged" in cleanup.stderr


def test_a_branch_never_checked_out_needs_nothing(tmp_path: Path) -> None:
    cleanup = tidying.clean_local(
        tmp_path,
        "docs/x",
        "main",
        run=FakeGit(current="main", has_branch=False),
    )
    assert cleanup == tidying.LocalCleanup(
        left=tidying.LeaveAction.NOT_ON_BRANCH,
        deleted=False,
    )


def test_the_base_is_updated_from_its_remote_tracking_ref_not_fetch_head() -> None:
    # git pull reads .git/FETCH_HEAD, which a concurrent fetch can leave naming the
    # branch twice; a fast-forward from origin/<base> does not depend on it.
    commands = tidying.update_commands("main")
    assert ["git", "merge", "-q", "--ff-only", "origin/main"] in commands
    assert not [command for command in commands if "pull" in command]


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
        cleanup = tidying.clean_local(path, "docs/x", "main")
        assert cleanup.left == tidying.LeaveAction.DETACHED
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
        cleanup = tidying.clean_local(path, "docs/x", "main")
        assert cleanup.left == tidying.LeaveAction.DETACHED
        assert not cleanup.deleted
        assert "not fully merged" in cleanup.stderr
