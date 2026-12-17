import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from iglootools.github.client import GitHub
from iglootools.github.prune import (
    Branch,
    DecisionReason,
    LocalKeepKind,
    PullState,
    WorktreeReason,
    plan,
)
from iglootools.github.worktree import BaseState, FastForwardAction
from iglootools.workspace import sync
from iglootools.workspace.repositories import OrganizationRepository
from iglootools.workspace.sync import (
    MISE_STEPS,
    SyncProblem,
    SyncProblemKind,
    SyncStep,
    SyncStepKind,
    SyncWarningKind,
)
from tests.conftest import UnexpectedCallError, commit, git

REPOSITORY = OrganizationRepository(
    "nbkp",
    archived=False,
    default_branch="main",
    ssh_url="",
    https_url="",
)


class FakeGitHub:
    """Answers what prune.gather and prune.delete_remote ask, from a table of pulls."""

    def __init__(
        self,
        remote: list[str],
        pulls: Mapping[str, Mapping[str, object]],
    ) -> None:
        self.remote = remote
        self.pulls = pulls
        self.deleted: list[str] = []

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com/repos/iglootools/nbkp")
        if (method, path) == ("GET", ""):
            return 200, b'{"default_branch": "main"}'
        if method == "GET" and path.startswith("/branches?"):
            names = ["main", *self.remote] if path.endswith("page=1") else []
            return 200, json.dumps([{"name": name} for name in names]).encode()
        if method == "GET" and path.startswith("/pulls?"):
            branch = path.split("head=iglootools:", 1)[1].split("&", 1)[0]
            found = self.pulls.get(branch)
            return 200, json.dumps([found] if found is not None else []).encode()
        if method == "GET" and path.startswith("/compare/"):
            return 200, b'{"ahead_by": 0}'
        if method == "DELETE" and path.startswith("/git/refs/heads/"):
            self.deleted.append(path.removeprefix("/git/refs/heads/"))
            return 204, b""
        raise UnexpectedCallError((method, path))


MERGED: Mapping[str, object] = {
    "number": 7,
    "state": "closed",
    "merged_at": "2026-11-27T00:00:00Z",
}
OPEN: Mapping[str, object] = {"number": 8, "state": "open", "merged_at": None}


def _merged_branch(clone: Path, name: str) -> None:
    """Push *name* with a commit, then merge it into origin's main from elsewhere."""
    git(clone, "switch", "-q", "-c", name)
    commit(clone, name.replace("/", "-"))
    git(clone, "push", "-q", "-u", "origin", name)
    merger = clone.parent / f"merger-{name.replace('/', '-')}"
    git(clone.parent, "clone", "-q", str(clone.parent / "origin.git"), str(merger))
    git(merger, "merge", "-q", "--ff-only", f"origin/{name}")
    git(merger, "push", "-q", "origin", "main")


def _sync(
    clone: Path,
    github: FakeGitHub,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> sync.SyncResult:
    """Sync *clone* as the commands do: after fetching it, unless a dry run."""
    if not dry_run:
        git(clone, "fetch", "-q", "--prune", "origin")
    return sync.sync_one(
        clone,
        REPOSITORY,
        GitHub("t", transport=github),
        force=force,
        dry_run=dry_run,
    )


def _switched(from_branch: str) -> SyncStep:
    return SyncStep(SyncStepKind.SWITCHED, branch="main", from_branch=from_branch)


FAST_FORWARDED = SyncStep(SyncStepKind.FAST_FORWARDED, branch="main")
INSTALLED = SyncStep(SyncStepKind.INSTALLED, commands=MISE_STEPS)


def _pruned(result: sync.SyncResult) -> list[tuple[str, str]]:
    """Return what pruning did: each worktree or branch copy it removed, and why."""
    worktrees = result.worktrees_pruned.removed if result.worktrees_pruned else []
    return [
        *((f"worktree {d.worktree.path}", d.reason) for d in worktrees),
        *(
            (where, pruned.decision.reason)
            for pruned in result.branches_pruned
            for where in [
                *(
                    [f"{pruned.decision.branch.name} on GitHub"]
                    if pruned.remote
                    else []
                ),
                *([f"local {pruned.decision.branch.name}"] if pruned.local else []),
            ]
        ),
    ]


def _prune_problems(result: sync.SyncResult) -> list[tuple[str, str]]:
    """Return each worktree or local branch pruning kept, and how."""
    failures = result.worktrees_pruned.failures if result.worktrees_pruned else []
    return [
        *((f"worktree {failure.path}", "refused") for failure in failures),
        *(
            (pruned.decision.branch.name, pruned.kept.kind)
            for pruned in result.branches_pruned
            if pruned.kept is not None
        ),
    ]


def _kept(result: sync.SyncResult) -> list[tuple[str, str, DecisionReason]]:
    return [(d.branch.name, d.branch.where, d.reason) for d in result.kept]


def test_a_merged_branch_is_left_for_an_up_to_date_main_and_deleted(
    clone: Path,
) -> None:
    _merged_branch(clone, "feat/x")
    github = FakeGitHub(["feat/x"], {"feat/x": MERGED})
    result = _sync(clone, github)
    assert result.steps == [_switched("feat/x"), FAST_FORWARDED]
    assert _pruned(result) == [
        ("feat/x on GitHub", DecisionReason.MERGED),
        ("local feat/x", DecisionReason.MERGED),
    ]
    assert result.problems == []
    assert github.deleted == ["feat/x"]
    assert git(clone, "branch", "--show-current").strip() == "main"
    assert git(clone, "rev-parse", "main") == git(clone, "rev-parse", "origin/main")
    assert "feat/x" not in git(clone, "branch")


def test_a_dry_run_says_the_same_and_changes_nothing(clone: Path) -> None:
    _merged_branch(clone, "feat/x")
    git(clone, "fetch", "-q", "origin")
    github = FakeGitHub(["feat/x"], {"feat/x": MERGED})
    result = _sync(clone, github, dry_run=True)
    assert result.steps == [_switched("feat/x"), FAST_FORWARDED]
    assert _pruned(result) == [
        ("feat/x on GitHub", DecisionReason.MERGED),
        ("local feat/x", DecisionReason.MERGED),
    ]
    assert github.deleted == []
    assert git(clone, "branch", "--show-current").strip() == "feat/x"


def test_uncommitted_changes_keep_the_checkout_where_it_is(clone: Path) -> None:
    _merged_branch(clone, "feat/x")
    (clone / "notes.txt").write_text("wip", encoding="utf-8")
    github = FakeGitHub(["feat/x"], {"feat/x": MERGED})
    result = _sync(clone, github)
    assert git(clone, "branch", "--show-current").strip() == "feat/x"
    assert result.problems == [
        SyncProblem(SyncProblemKind.UNCOMMITTED_CHANGES, branch="feat/x"),
    ]
    assert _prune_problems(result) == [("feat/x", LocalKeepKind.CHECKED_OUT)]
    assert FAST_FORWARDED in result.steps


def test_a_branch_with_an_open_pull_request_is_kept_and_reported(
    clone: Path,
) -> None:
    git(clone, "switch", "-q", "-c", "feat/y")
    commit(clone, "y")
    git(clone, "switch", "-q", "main")
    github = FakeGitHub([], {"feat/y": OPEN})
    result = _sync(clone, github)
    assert _kept(result) == [("feat/y", "local", DecisionReason.OPEN)]
    assert result.steps == []
    assert _pruned(result) == []
    assert result.problems == []


def test_a_merged_branch_with_local_commits_is_kept_locally(clone: Path) -> None:
    _merged_branch(clone, "feat/x")
    commit(clone, "unpushed")
    git(clone, "switch", "-q", "main")
    github = FakeGitHub(["feat/x"], {"feat/x": MERGED})
    result = _sync(clone, github)
    assert ("feat/x on GitHub", DecisionReason.MERGED) in _pruned(result)
    assert _prune_problems(result) == [("feat/x", LocalKeepKind.REFUSED)]
    assert "feat/x" in git(clone, "branch")


def _ignore_agent_worktrees(clone: Path) -> None:
    (clone / ".git" / "info" / "exclude").write_text(
        ".claude/worktrees/\n",
        encoding="utf-8",
    )


def test_other_worktrees_are_listed_relative_to_the_checkout(clone: Path) -> None:
    _ignore_agent_worktrees(clone)
    git(clone, "worktree", "add", "-q", "-b", "agent", ".claude/worktrees/a")
    git(clone, "worktree", "lock", ".claude/worktrees/a")
    result = _sync(clone, FakeGitHub([], {}))
    assert [(w.path, w.branch, w.locked) for w in result.worktrees] == [
        (Path(".claude/worktrees/a"), "agent", True),
    ]
    assert result.worktrees[0].kept is not None
    assert not result.worktrees[0].kept.remove
    assert _kept(result) == [("agent", "local", DecisionReason.NO_PULL)]


def test_an_agent_s_merged_worktree_and_branch_are_removed(clone: Path) -> None:
    _ignore_agent_worktrees(clone)
    path = ".claude/worktrees/agent-a1"
    git(clone, "worktree", "add", "-q", "-b", "worktree-agent-a1", path)
    result = _sync(clone, FakeGitHub([], {}))
    assert result.steps == []
    assert _pruned(result) == [
        (f"worktree {path}", WorktreeReason.MERGED),
        ("local worktree-agent-a1", DecisionReason.MERGED_AGENT_WORK),
    ]
    assert result.problems == []
    assert _prune_problems(result) == []
    assert result.worktrees == []
    assert "worktree-agent-a1" not in git(clone, "branch")


def test_an_agent_s_unmerged_worktree_and_branch_are_kept(clone: Path) -> None:
    _ignore_agent_worktrees(clone)
    path = ".claude/worktrees/agent-a1"
    git(clone, "worktree", "add", "-q", "-b", "worktree-agent-a1", path)
    commit(clone / path, "work")
    result = _sync(clone, FakeGitHub([], {}))
    assert _pruned(result) == []
    assert [(w.path, w.branch, w.locked) for w in result.worktrees] == [
        (Path(path), "worktree-agent-a1", False),
    ]
    assert _kept(result) == [
        ("worktree-agent-a1", "local", DecisionReason.UNMERGED_AGENT_WORK),
    ]


def test_a_clean_checkout_on_unmerged_work_stays_with_a_warning(clone: Path) -> None:
    git(clone, "switch", "-q", "-c", "feat/y")
    commit(clone, "y")
    result = _sync(clone, FakeGitHub([], {"feat/y": OPEN}))
    assert git(clone, "branch", "--show-current").strip() == "feat/y"
    assert [(w.kind, w.branch, w.base) for w in result.warnings] == [
        (SyncWarningKind.LEFT_UNMERGED, "feat/y", "main"),
    ]
    assert result.warnings[0].decision is not None
    assert result.warnings[0].decision.reason == DecisionReason.OPEN
    assert result.problems == []


def test_force_switches_a_clean_checkout_off_unmerged_work(clone: Path) -> None:
    git(clone, "switch", "-q", "-c", "feat/y")
    commit(clone, "y")
    result = _sync(clone, FakeGitHub([], {"feat/y": OPEN}), force=True)
    assert git(clone, "branch", "--show-current").strip() == "main"
    assert result.steps[0] == _switched("feat/y")
    assert _kept(result) == [("feat/y", "local", DecisionReason.OPEN)]


def test_pruning_deletes_a_merged_branch_and_leaves_main_where_it_is(
    clone: Path,
) -> None:
    _merged_branch(clone, "feat/x")
    git(clone, "fetch", "-q", "origin")
    before = git(clone, "rev-parse", "main")
    github = FakeGitHub(["feat/x"], {"feat/x": MERGED})
    result = sync.prune_one(
        clone,
        REPOSITORY,
        GitHub("t", transport=github),
        dry_run=False,
    )
    assert result.steps == [_switched("feat/x")]
    assert _pruned(result) == [
        ("feat/x on GitHub", DecisionReason.MERGED),
        ("local feat/x", DecisionReason.MERGED),
    ]
    assert result.problems == []
    assert git(clone, "rev-parse", "main") == before
    assert "feat/x" not in git(clone, "branch")


def test_pruning_leaves_a_checkout_with_changes_on_unmerged_work_alone(
    clone: Path,
) -> None:
    git(clone, "switch", "-q", "-c", "feat/y")
    (clone / "wip.txt").write_text("wip\n", encoding="utf-8")
    github = FakeGitHub(["feat/y"], {"feat/y": OPEN})
    result = sync.prune_one(
        clone,
        REPOSITORY,
        GitHub("t", transport=github),
        dry_run=False,
    )
    assert result.problems == []
    assert result.warnings == []
    assert git(clone, "branch", "--show-current").strip() == "feat/y"


class FakeMise:
    """Answers each mise command with *failing* failed, and records them."""

    def __init__(self, failing: tuple[str, ...] = ()) -> None:
        self.failing = failing
        self.ran: list[tuple[str, ...]] = []

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.ran.append(tuple(command))
        failed = tuple(command) == self.failing
        return subprocess.CompletedProcess(
            list(command),
            1 if failed else 0,
            "",
            f"mise ERROR {directory.name}: boom\n" if failed else "",
        )


def test_installing_runs_mise_install_then_deps(tmp_path: Path) -> None:
    mise = FakeMise()
    result = sync.install_tools(tmp_path, run=mise)
    assert mise.ran == [("mise", "install"), ("mise", "deps", "install")]
    assert result.problems == []


def test_a_failed_install_stops_before_deps_as_a_problem(tmp_path: Path) -> None:
    mise = FakeMise(failing=("mise", "install"))
    result = sync.install_tools(tmp_path, run=mise)
    assert mise.ran == [("mise", "install")]
    assert result.problems == [
        SyncProblem(
            SyncProblemKind.INSTALL_FAILED,
            command=("mise", "install"),
            output=f"mise ERROR {tmp_path.name}: boom",
        ),
    ]


def test_a_checkout_without_mise_toml_installs_nothing(clone: Path) -> None:
    mise = FakeMise()
    result = sync.sync_one(
        clone,
        REPOSITORY,
        GitHub("t", transport=FakeGitHub([], {})),
        force=False,
        dry_run=False,
        install=True,
        tools=mise,
    )
    assert INSTALLED not in result.steps
    assert mise.ran == []


def test_a_dry_run_says_it_would_install(clone: Path) -> None:
    commit(clone, "mise.toml")
    mise = FakeMise()
    result = sync.sync_one(
        clone,
        REPOSITORY,
        GitHub("t", transport=FakeGitHub([], {})),
        force=False,
        dry_run=True,
        install=True,
        tools=mise,
    )
    assert result.steps == [INSTALLED]
    assert mise.ran == []


def test_sync_installs_after_bringing_the_checkout_in_line(clone: Path) -> None:
    commit(clone, "mise.toml")
    mise = FakeMise()
    result = sync.sync_one(
        clone,
        REPOSITORY,
        GitHub("t", transport=FakeGitHub([], {})),
        force=False,
        dry_run=False,
        install=True,
        tools=mise,
    )
    assert result.steps[-1] == INSTALLED
    assert mise.ran == [("mise", "install"), ("mise", "deps", "install")]


def _facts(
    *,
    current: str,
    clean: bool = True,
    merged: tuple[str, ...] = (),
) -> sync.SyncFacts:
    branches = [
        Branch(
            name,
            on_remote=True,
            local=True,
            protected=False,
            pull=PullState.MERGED,
            pull_number=7,
        )
        for name in merged
    ]
    return sync.SyncFacts(
        name="nbkp",
        path=Path("/w/nbkp"),
        base="main",
        decisions=plan(branches, "main"),
        current=current,
        clean=clean,
        base_state=BaseState(
            base="main",
            ours="a",
            theirs="b",
            behind_only=True,
            checkout=None,
            clean=False,
        ),
        agent_worktrees=[],
        has_mise_toml=False,
    )


class TestPlanSync:
    def test_a_switch_makes_the_fast_forward_a_merge_in_the_checkout(self) -> None:
        planned = sync.plan_sync(
            _facts(current="feat/x", merged=("feat/x",)),
            force=False,
            fast_forward=True,
            install=False,
        )
        assert planned.steps == [_switched("feat/x"), FAST_FORWARDED]
        assert planned.fast_forward is not None
        assert planned.fast_forward.action == FastForwardAction.MERGE
        assert planned.fast_forward.state.checkout == Path("/w/nbkp")

    def test_a_branch_the_switch_leaves_is_deleted_locally_too(self) -> None:
        planned = sync.plan_sync(
            _facts(current="feat/x", merged=("feat/x",)),
            force=False,
            fast_forward=True,
            install=False,
        )
        assert [(p.remote, p.local, p.kept) for p in planned.deletions] == [
            (True, True, None),
        ]

    def test_without_a_switch_the_checked_out_branch_is_kept_locally(self) -> None:
        planned = sync.plan_sync(
            _facts(current="feat/x", clean=False, merged=("feat/x",)),
            force=False,
            fast_forward=True,
            install=False,
        )
        assert [p.kept.kind if p.kept else None for p in planned.deletions] == [
            LocalKeepKind.CHECKED_OUT,
        ]
        assert planned.fast_forward is not None
        assert planned.fast_forward.action == FastForwardAction.MOVE_REF

    def test_pruning_neither_fast_forwards_nor_installs(self) -> None:
        facts = replace(_facts(current="main"), base_state=None, has_mise_toml=True)
        planned = sync.plan_sync(
            facts,
            force=False,
            fast_forward=False,
            install=False,
        )
        assert planned.steps == []
        assert planned.fast_forward is None


def test_a_dry_run_returns_the_plan_the_real_run_carries_out(clone: Path) -> None:
    _merged_branch(clone, "feat/x")
    git(clone, "fetch", "-q", "origin")
    github = FakeGitHub(["feat/x"], {"feat/x": MERGED})
    dry = _sync(clone, github, dry_run=True)
    real = _sync(clone, github)
    assert dry.plan == real.plan
    assert real.steps == dry.steps
