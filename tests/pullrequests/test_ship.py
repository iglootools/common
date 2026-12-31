import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

import pytest

from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests import ship
from iglootools.pullrequests.events import Branched, Opened, Pushed
from iglootools.pullrequests.ship import CheckoutState, Refusal, RefusalKind, ShipPlan
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git.commitlint import Commit
from iglootools.tools.git.local import GitStepError
from tests.conftest import UnexpectedCallError, advance_origin, commit, git

REPO = Repository("iglootools", "common")
BUMP = Commit(
    CommitSha("abc123"),
    "chore(mbp2023): install nbkp 2.6",
    "It mounts faster.\n\nCo-Authored-By: A <a@example.com>",
)
OTHER = Commit(CommitSha("def456"), "docs: describe nbkp", "")


def _state(
    *commits: Commit,
    branch: str = "main",
    clean: bool = True,
) -> CheckoutState:
    return CheckoutState(branch, "main", commits, clean)


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("chore(mbp2023): install nbkp 2.6", "chore/mbp2023/install-nbkp-2.6"),
        ("fix: Keep `x`, and y...", "fix/keep-x-and-y"),
        ("chore: regenerate mise.lock", "chore/regenerate-mise-lock"),
        ("feat(a/b)!: add c", "feat/a/b/add-c"),
        (f"feat: {'word ' * 20}", f"feat/{'-'.join(['word'] * 10)}"),
        ("install nbkp 2.6", None),
        ("chore: 日本", None),
    ],
)
def test_branch_name_follows_the_subject(subject: str, expected: str | None) -> None:
    assert ship.branch_name(subject) == expected


class TestPlanShipping:
    def test_a_commit_on_the_default_branch_gets_a_branch_named_after_it(self) -> None:
        assert ship.plan_shipping(_state(BUMP)) == ShipPlan(
            branch="chore/mbp2023/install-nbkp-2.6",
            base="main",
            creates_branch=True,
            commits=(BUMP,),
            title=BUMP.subject,
            body="It mounts faster.",
        )

    def test_commits_on_another_branch_stay_there(self) -> None:
        planned = ship.plan_shipping(
            _state(BUMP, OTHER, branch="chore/x"),
            branch="chore/x",
            title="chore: update nbkp",
        )
        assert isinstance(planned, ShipPlan)
        assert (planned.branch, planned.creates_branch) == ("chore/x", False)
        assert planned.body == f"- {BUMP.subject}\n- {OTHER.subject}"

    @pytest.mark.parametrize(
        ("state", "branch", "kind"),
        [
            (_state(), None, RefusalKind.NOTHING_TO_SHIP),
            (_state(BUMP, branch=""), None, RefusalKind.DETACHED),
            (_state(BUMP, clean=False), None, RefusalKind.UNCOMMITTED),
            (_state(BUMP, OTHER), "chore/x", RefusalKind.TITLE_NEEDED),
            (_state(BUMP), "main", RefusalKind.BRANCH_NEEDED),
            (
                _state(Commit(CommitSha("a"), "wip", "")),
                None,
                RefusalKind.BRANCH_NEEDED,
            ),
            (
                _state(BUMP, branch="chore/x"),
                "chore/y",
                RefusalKind.BRANCH_NOT_APPLICABLE,
            ),
        ],
    )
    def test_what_needs_a_person_is_refused(
        self,
        state: CheckoutState,
        branch: str | None,
        kind: RefusalKind,
    ) -> None:
        planned = ship.plan_shipping(state, branch=branch)
        assert isinstance(planned, Refusal)
        assert planned.kind is kind


@pytest.mark.parametrize(
    ("subject", "expected"),
    [("chore: update nbkp", "chore/update-nbkp"), ("wip", None)],
)
def test_a_branch_of_another_name_needs_confirming(
    subject: str,
    expected: str | None,
) -> None:
    state = _state(Commit(CommitSha("a"), subject, ""), branch="feat/x")
    refused = ship.plan_shipping(state)
    assert isinstance(refused, Refusal)
    assert refused.kind is RefusalKind.BRANCH_UNCONFIRMED
    assert refused.expected == expected
    assert isinstance(ship.plan_shipping(state, branch="feat/x"), ShipPlan)


def test_a_name_another_branch_has_is_refused() -> None:
    expected = "chore/mbp2023/install-nbkp-2.6"
    state = replace(_state(BUMP), branches=frozenset({"main", expected}))
    refused = ship.plan_shipping(state)
    assert isinstance(refused, Refusal)
    assert (refused.kind, refused.expected) == (RefusalKind.BRANCH_TAKEN, expected)
    on_it = ship.plan_shipping(replace(state, branch=expected))
    assert isinstance(on_it, ShipPlan)
    assert (on_it.branch, on_it.creates_branch) == (expected, False)


def test_branches_only_on_origin_are_read_without_fetching_them(clone: Path) -> None:
    other = clone.parent / "elsewhere"
    git(clone.parent, "clone", "-q", str(clone.parent / "origin.git"), str(other))
    git(other, "push", "-q", "origin", "HEAD:refs/heads/chore/x")
    git(clone, "branch", "feat/y")
    assert ship.read_checkout(clone, "main").branches == {"main", "chore/x", "feat/y"}


class FakeGitHub:
    """Answers for one pull request, #7, whose head is what origin's branch holds."""

    def __init__(self, origin: Path, branch: str, *, is_open: bool = False) -> None:
        self.origin = origin
        self.branch = branch
        self.is_open = is_open
        self.merged = False
        self.opened: list[object] = []

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com/repos/iglootools/common")
        return 200, json.dumps(self._answer(method, path, body)).encode()

    def _answer(self, method: str, path: str, body: bytes | None) -> object:
        match method, path.partition("?")[0].split("/")[1:]:
            case "GET", ["pulls"]:
                return [{"number": 7, "state": "open"}] if self.is_open else []
            case "POST", ["pulls"] if body is not None:
                self.opened.append(json.loads(body))
                return {"number": 7}
            case "GET", ["pulls", "7"]:
                return self._pull()
            case "GET", ["rules", *_]:
                return []
            case "GET", ["commits", _, "check-runs"]:
                run = {"name": "x", "status": "completed", "conclusion": "success"}
                return {"check_runs": [run]}
            case "GET", ["commits", _, "status"]:
                return {"statuses": []}
            case "PUT", ["pulls", "7", "merge"]:
                self.merged = True
                return {"merged": True}
            case "DELETE", ["git", "refs", "heads", *_]:
                return {}
            case _:
                raise UnexpectedCallError((method, path))

    def _pull(self) -> object:
        repo = {"full_name": REPO.slug}
        sha = git(self.origin, "rev-parse", f"refs/heads/{self.branch}").strip()
        return {
            "number": 7,
            "state": "closed" if self.merged else "open",
            "merged": self.merged,
            "mergeable_state": "clean",
            "head": {"sha": sha, "ref": self.branch, "repo": repo},
            "base": {"ref": "main", "repo": repo},
        }


def _ship(
    clone: Path,
    fake: FakeGitHub,
    *,
    merge_it: bool = True,
    meanwhile: Callable[[], object] = lambda: None,
) -> tuple[ship.ShipResult, list[ship.ShipEvent]]:
    git(clone, "config", "user.name", "t")
    git(clone, "config", "user.email", "t@t")
    planned = ship.plan_shipping(
        ship.read_checkout(clone, "main"),
        title="chore: add a file",
    )
    assert isinstance(planned, ShipPlan)
    meanwhile()
    events: list[ship.ShipEvent] = []
    result = ship.ship(
        clone,
        GitHub("token", transport=fake),
        REPO,
        planned,
        merge_it=merge_it,
        report=events.append,
        sleep=lambda _seconds: None,
        now=lambda: 0.0,
    )
    return result, events


class TestShip:
    branch = "chore/add-a-file"

    def _fake(self, clone: Path, *, is_open: bool = False) -> FakeGitHub:
        return FakeGitHub(clone.parent / "origin.git", self.branch, is_open=is_open)

    def test_a_commit_on_main_is_rebased_on_its_branch_and_merged(
        self,
        clone: Path,
    ) -> None:
        commit(clone, "change")
        upstream = advance_origin(clone)
        fake = self._fake(clone)
        result, events = _ship(clone, fake)
        assert result.merge is not None
        assert result.merge.merged
        assert events == [Branched(self.branch), Pushed(self.branch), Opened(REPO, 7)]
        assert fake.opened == [
            {
                "head": self.branch,
                "base": "main",
                "title": "chore: add a file",
                "body": "",
            },
        ]
        assert git(clone, "rev-parse", "main").strip() == upstream
        assert git(clone, "rev-parse", "HEAD^").strip() == upstream
        pushed = git(clone, "rev-parse", f"origin/{self.branch}")
        assert pushed == git(clone, "rev-parse", "HEAD")

    def test_running_again_pushes_the_rewrite_and_resumes_the_pull_request(
        self,
        clone: Path,
    ) -> None:
        commit(clone, "change")
        _ship(clone, self._fake(clone), merge_it=False)
        git(clone, "commit", "-q", "--amend", "-m", "fixed")
        fake = self._fake(clone, is_open=True)
        result, events = _ship(clone, fake, merge_it=False)
        assert result == ship.ShipResult(7)
        assert events == [Pushed(self.branch), Opened(REPO, 7, resumed=True)]
        assert fake.opened == []

    def test_a_branch_pushed_since_the_check_is_never_overwritten(
        self,
        clone: Path,
    ) -> None:
        origin = clone.parent / "origin.git"

        def push_theirs() -> None:
            git(origin, "update-ref", f"refs/heads/{self.branch}", "main")
            git(clone, "fetch", "-q", "origin")

        commit(clone, "change")
        with pytest.raises(GitStepError):
            _ship(clone, self._fake(clone), meanwhile=push_theirs)
        theirs = git(origin, "rev-parse", self.branch)
        assert theirs == git(origin, "rev-parse", "main")

    def test_a_conflict_leaves_the_commit_on_its_branch_with_no_rebase_under_way(
        self,
        clone: Path,
    ) -> None:
        (clone / "second").write_text("ours", encoding="utf-8")
        git(clone, "add", "second")
        git(clone, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
        ours = git(clone, "rev-parse", "HEAD")
        advance_origin(clone)
        with pytest.raises(ship.RebaseError) as caught:
            _ship(clone, self._fake(clone))
        assert "second" in caught.value.output
        assert git(clone, "rev-parse", "HEAD") == ours
        assert git(clone, "branch", "--show-current").strip() == self.branch


def test_read_checkout_ignores_untracked_files_but_not_changes(clone: Path) -> None:
    (clone / "untracked").write_text("x", encoding="utf-8")
    expected = replace(_state(), branches=frozenset({"main"}))
    assert ship.read_checkout(clone, "main") == expected
    (clone / "first").write_text("changed", encoding="utf-8")
    assert not ship.read_checkout(clone, "main").clean
