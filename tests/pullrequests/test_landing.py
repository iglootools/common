from pathlib import Path

from iglootools.pullrequests import landing
from iglootools.tools.git.worktree import FastForward, FastForwardAction
from tests.conftest import commit, git

BRANCH = "chore/x"


def _merged_on_origin(clone: Path, branch: str) -> str:
    """Push *branch* from *clone*, then merge and delete it on origin; return main."""
    git(clone, "switch", "-q", "-c", branch)
    commit(clone, "pins")
    git(clone, "push", "-q", "-u", "origin", branch)
    git(clone, "switch", "-q", "main")
    merger = clone.parent / "merger"
    git(clone.parent, "clone", "-q", str(clone.parent / "origin.git"), str(merger))
    git(merger, "merge", "-q", "--ff-only", f"origin/{branch}")
    git(merger, "push", "-q", "origin", "main", f":{branch}")
    return git(merger, "rev-parse", "HEAD").strip()


class TestTidyAfterMerge:
    def test_the_branch_goes_and_main_is_fast_forwarded(self, clone: Path) -> None:
        head = _merged_on_origin(clone, BRANCH)
        said = landing.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            branch_deleted=True,
            skip_fast_forward=False,
        )
        assert said == FastForward(FastForwardAction.MERGE, clone)
        assert git(clone, "rev-parse", "main").strip() == head
        assert BRANCH not in git(clone, "branch")

    def test_a_checkout_on_the_branch_keeps_it_and_is_not_switched(
        self,
        clone: Path,
    ) -> None:
        head = _merged_on_origin(clone, BRANCH)
        git(clone, "switch", "-q", BRANCH)
        said = landing.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            branch_deleted=True,
            skip_fast_forward=False,
        )
        assert said == FastForward(FastForwardAction.MOVE_REF)
        assert git(clone, "branch", "--show-current").strip() == BRANCH
        assert git(clone, "rev-parse", "main").strip() == head

    def test_main_with_changes_in_its_checkout_is_left_alone(
        self,
        clone: Path,
    ) -> None:
        _merged_on_origin(clone, BRANCH)
        before = git(clone, "rev-parse", "main")
        (clone / "first").write_text("edited", encoding="utf-8")
        said = landing.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            branch_deleted=True,
            skip_fast_forward=False,
        )
        assert said == FastForward(FastForwardAction.HAS_CHANGES, clone)
        assert git(clone, "rev-parse", "main") == before

    def test_skip_fast_forward_leaves_main_and_says_nothing(self, clone: Path) -> None:
        _merged_on_origin(clone, BRANCH)
        before = git(clone, "rev-parse", "main")
        said = landing.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            branch_deleted=True,
            skip_fast_forward=True,
        )
        assert said is None
        assert git(clone, "rev-parse", "main") == before
        assert BRANCH not in git(clone, "branch")
