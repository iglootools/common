import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from iglootools.github import prune
from iglootools.github.client import GitHub, Repository
from iglootools.github.prune import AgentWorktree, Branch, PullState
from tests.conftest import UnexpectedCallError, commit, git

REPO = Repository("iglootools", "nbkp")


def _branch(
    name: str,
    pull: PullState = PullState.NONE,
    *,
    protected: bool = False,
    ahead: int = 0,
) -> Branch:
    return Branch(
        name,
        on_remote=True,
        local=False,
        protected=protected,
        pull=pull,
        pull_number=3,
        ahead=ahead,
    )


@pytest.mark.parametrize(
    ("branch", "delete", "reason"),
    [
        (_branch("feat/x", PullState.MERGED), True, "#3 merged"),
        (
            _branch("renovate/all", PullState.MERGED, ahead=2),
            False,
            "2 commit(s) pushed after #3 merged",
        ),
        (_branch("renovate/all", PullState.OPEN), False, "#3 open"),
        (_branch("fix/y", PullState.CLOSED), False, "#3 closed without merging"),
        (_branch("gh-pages"), False, "no pull request"),
        (_branch("release", PullState.MERGED, protected=True), False, "protected"),
        (_branch("main", PullState.MERGED), False, "default branch"),
    ],
)
def test_only_a_branch_whose_latest_pull_request_merged_is_deleted(
    branch: Branch,
    *,
    delete: bool,
    reason: str,
) -> None:
    assert prune.decide(branch, "main") == prune.Decision(
        branch,
        delete=delete,
        reason=reason,
    )


def _local(name: str, *, local_ahead: int = 0) -> Branch:
    return Branch(
        name,
        on_remote=False,
        local=True,
        protected=False,
        pull=PullState.NONE,
        local_ahead=local_ahead,
    )


@pytest.mark.parametrize(
    ("branch", "delete", "reason"),
    [
        (_local("worktree-agent-a1"), True, "Claude Code's, nothing main lacks"),
        (_local("worktree-agent-a1", local_ahead=2), False, "2 commit(s) main lacks"),
        (_local("feat/x"), False, "no pull request"),
        (_branch("worktree-agent-a1"), False, "no pull request"),
    ],
)
def test_a_claude_code_branch_is_deleted_only_when_local_and_all_merged(
    branch: Branch,
    *,
    delete: bool,
    reason: str,
) -> None:
    assert prune.decide(branch, "main") == prune.Decision(
        branch,
        delete=delete,
        reason=reason,
    )


def _worktree(
    *,
    locked: bool = False,
    changed: bool = False,
    ahead: int = 0,
) -> AgentWorktree:
    return AgentWorktree(
        Path(".claude/worktrees/agent-a1"),
        "worktree-agent-a1",
        locked=locked,
        changed=changed,
        ahead=ahead,
    )


@pytest.mark.parametrize(
    ("worktree", "remove", "reason"),
    [
        (_worktree(), True, "nothing main lacks"),
        (_worktree(ahead=3), False, "3 commit(s) main lacks"),
        (_worktree(changed=True), False, "uncommitted changes"),
        (
            _worktree(locked=True),
            False,
            "locked, so an agent may still be using it",
        ),
    ],
)
def test_an_agent_worktree_is_removed_only_when_idle_clean_and_merged(
    worktree: AgentWorktree,
    *,
    remove: bool,
    reason: str,
) -> None:
    assert prune.decide_worktree(worktree, "main") == prune.WorktreeDecision(
        worktree,
        remove=remove,
        reason=reason,
    )


def _agent(clone: Path, name: str, *start: str) -> Path:
    """Add the worktree Claude Code would for agent *name*, ignored as projects do."""
    (clone / ".git" / "info" / "exclude").write_text(
        ".claude/worktrees/\n",
        encoding="utf-8",
    )
    path = clone / ".claude" / "worktrees" / name
    git(clone, "worktree", "add", "-q", "-b", f"worktree-{name}", str(path), *start)
    return path


class TestPruneWorktrees:
    def test_a_merged_worktree_is_removed_and_the_others_kept(
        self,
        clone: Path,
    ) -> None:
        _agent(clone, "agent-merged")
        commit(_agent(clone, "agent-ahead"), "work")
        (_agent(clone, "agent-changed") / "wip").write_text("wip", encoding="utf-8")
        locked = _agent(clone, "agent-locked")
        git(clone, "worktree", "lock", str(locked))
        git(clone, "worktree", "add", "-q", "-b", "elsewhere", str(clone.parent / "x"))
        pruned = prune.prune_worktrees(clone, "main", dry_run=False)
        assert pruned.done == [
            "removed the worktree .claude/worktrees/agent-merged (nothing main lacks)",
        ]
        assert pruned.problems == []
        assert {
            str(decision.worktree.path): decision.reason
            for decision in pruned.decisions
            if not decision.remove
        } == {
            ".claude/worktrees/agent-ahead": "1 commit(s) main lacks",
            ".claude/worktrees/agent-changed": "uncommitted changes",
            ".claude/worktrees/agent-locked": (
                "locked, so an agent may still be using it"
            ),
        }
        assert not (clone / ".claude" / "worktrees" / "agent-merged").exists()
        assert (clone.parent / "x").is_dir()

    def test_a_dry_run_says_what_it_would_remove_and_removes_nothing(
        self,
        clone: Path,
    ) -> None:
        path = _agent(clone, "agent-merged")
        pruned = prune.prune_worktrees(clone, "main", dry_run=True)
        assert pruned.done == [
            (
                "would remove the worktree .claude/worktrees/agent-merged"
                " (nothing main lacks)"
            ),
        ]
        assert path.is_dir()

    def test_the_worktree_it_runs_from_is_left_alone(self, clone: Path) -> None:
        path = _agent(clone, "agent-self")
        pruned = prune.prune_worktrees(path, "main", dry_run=False)
        assert pruned.decisions == []
        assert path.is_dir()


def test_count_local_work_counts_only_claude_code_branches(clone: Path) -> None:
    commit(_agent(clone, "agent-a1"), "work")
    git(clone, "branch", "feat/x")
    branches = prune.count_local_work(
        clone,
        "main",
        [_local("worktree-agent-a1"), _local("feat/x")],
    )
    assert [(branch.name, branch.local_ahead) for branch in branches] == [
        ("worktree-agent-a1", 1),
        ("feat/x", 0),
    ]


class FakeGitHub:
    def __init__(
        self,
        branch_pages: list[list[dict[str, object]]],
        pulls: Mapping[str, list[dict[str, object]]],
        ahead: Mapping[str, int] | None = None,
    ) -> None:
        self.branch_pages = branch_pages
        self.pulls = pulls
        self.ahead = ahead or {}
        self.compared: list[str] = []

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com")
        if path == "/repos/iglootools/nbkp":
            return 200, json.dumps({"default_branch": "main"}).encode()
        if path.startswith("/repos/iglootools/nbkp/branches?"):
            page = int(path.rsplit("page=", 1)[1])
            return 200, json.dumps(self.branch_pages[page - 1]).encode()
        if path.startswith("/repos/iglootools/nbkp/pulls?"):
            head = path.split("head=iglootools:", 1)[1].split("&", 1)[0]
            return 200, json.dumps(self.pulls.get(head, [])).encode()
        if path.startswith("/repos/iglootools/nbkp/compare/main..."):
            branch = path.removeprefix("/repos/iglootools/nbkp/compare/main...")
            self.compared.append(branch)
            return 200, json.dumps({"ahead_by": self.ahead.get(branch, 0)}).encode()
        raise UnexpectedCallError((method, path))


def test_gather_reads_every_page_and_each_branch_s_latest_pull_request() -> None:
    full_page: list[dict[str, object]] = [
        {"name": f"b{i}", "protected": False} for i in range(100)
    ]
    fake = FakeGitHub(
        [full_page, [{"name": "main", "protected": True}, {"name": "gh-pages"}]],
        {
            "b0": [
                {"number": 9, "state": "closed", "merged_at": "2026-11-21T00:00:00Z"},
            ],
            "b1": [{"number": 8, "state": "open", "merged_at": None}],
            "b2": [{"number": 7, "state": "closed", "merged_at": None}],
        },
    )
    default, branches = prune.gather(GitHub("t", transport=fake), REPO, ["local-only"])
    by_name = {branch.name: branch for branch in branches}
    assert default == "main"
    assert "main" not in by_name
    assert len(branches) == 102  # 100 + gh-pages + local-only
    assert (by_name["b0"].pull, by_name["b0"].pull_number) == (PullState.MERGED, 9)
    assert by_name["b1"].pull == PullState.OPEN
    assert by_name["b2"].pull == PullState.CLOSED
    assert by_name["gh-pages"].pull == PullState.NONE
    assert by_name["local-only"].local
    assert not by_name["local-only"].on_remote


def test_gather_counts_the_commits_a_merged_branch_gained_after_its_merge() -> None:
    merged: list[dict[str, object]] = [
        {"number": 9, "state": "closed", "merged_at": "2026-11-21T00:00:00Z"},
    ]
    fake = FakeGitHub(
        [[{"name": "renovate/all"}, {"name": "feat/x"}, {"name": "fix/open"}]],
        {
            "renovate/all": merged,
            "feat/x": merged,
            "fix/open": [{"number": 8, "state": "open", "merged_at": None}],
        },
        ahead={"renovate/all": 2},
    )
    _, branches = prune.gather(GitHub("t", transport=fake), REPO, ["local/merged"])
    by_name = {branch.name: branch.ahead for branch in branches}
    assert by_name == {"feat/x": 0, "fix/open": 0, "local/merged": 0, "renovate/all": 2}
    assert sorted(fake.compared) == ["feat/x", "renovate/all"]
