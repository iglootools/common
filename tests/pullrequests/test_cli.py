from pathlib import Path

import pytest

from iglootools.pullrequests.cli.repo.merge_when_green_cmd import tidy_checkout
from tests.conftest import commit, git


def test_tidying_a_worktree_fast_forwards_the_base_and_says_how_to_remove_it(
    clone: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = clone.parent / "worktree"
    git(clone, "worktree", "add", "-q", "-b", "docs/x", str(path), "origin/main")
    commit(path, "change")
    git(path, "push", "-q", "-u", "origin", "docs/x")
    git(clone, "fetch", "-q", "origin", "docs/x")
    git(
        clone.parent / "origin.git",
        "update-ref",
        "refs/heads/main",
        "refs/heads/docs/x",
    )
    tidy_checkout(path, "docs/x", "main")
    out = capsys.readouterr().out
    assert "Detached this worktree at origin/main" in out
    assert "Deleted the local docs/x." in out
    assert ": fast-forwarded main." in out
    assert f"git worktree remove {path.resolve()}" in out
    assert git(clone, "rev-parse", "main") == git(clone, "rev-parse", "origin/main")
