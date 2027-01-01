import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from iglootools.common.release import (
    bumping,
    events as release_events,
    plan,
    releasing,
    tagging,
)
from iglootools.common.release.plan import FULL, Plan, PlanKind, Stage as ReleaseStage
from iglootools.commonpins.commonreleases import COMMON
from iglootools.foundation.process import capture
from iglootools.foundation.versions import parse_version
from iglootools.pullrequests.events import Opened
from iglootools.pullrequests.pulls import PullState
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git import worktree
from tests.conftest import UnexpectedCallError, git


@pytest.mark.parametrize(
    ("current", "version", "plugin_tag", "plain_tag", "kind", "stages"),
    [
        ("1.32.2", "1.33.0", False, False, PlanKind.FULL, FULL),
        (
            "1.33.0",
            "1.33.0",
            False,
            False,
            PlanKind.RESUME_AFTER_BUMP,
            (ReleaseStage.PLUGIN_TAG, ReleaseStage.PLAIN_TAG),
        ),
        (
            "1.33.0",
            "1.33.0",
            True,
            False,
            PlanKind.RESUME_AFTER_PLUGIN_TAG,
            (ReleaseStage.PLAIN_TAG,),
        ),
        ("1.33.0", "1.33.0", True, True, PlanKind.ALREADY_RELEASED, ()),
        ("1.34.0", "1.33.0", True, True, PlanKind.ALREADY_RELEASED, ()),
        ("1.33.0", "1.33.0", False, True, PlanKind.PLAIN_TAG_ALONE, ()),
        ("1.32.2", "1.33.0", True, False, PlanKind.TAG_WITHOUT_BUMP, ()),
        ("1.32.2", "1.31.9", False, False, PlanKind.NOT_NEWER, ()),
    ],
)
def test_the_plan_follows_what_github_already_has(
    current: str,
    version: str,
    *,
    plugin_tag: bool,
    plain_tag: bool,
    kind: PlanKind,
    stages: tuple[ReleaseStage, ...],
) -> None:
    now, asked = parse_version(current), parse_version(version)
    assert plan.plan(
        now,
        asked,
        plugin_tag=plugin_tag,
        plain_tag=plain_tag,
    ) == Plan(kind, asked, now, stages)


CLOSED_BUMP = {
    "number": 9,
    "state": "closed",
    "merged": False,
    "draft": False,
    "mergeable_state": "unknown",
    "head": {
        "sha": "a" * 40,
        "ref": "chore/release-1.33.0",
        "repo": {"full_name": COMMON.slug},
    },
    "base": {"ref": "main", "repo": {"full_name": COMMON.slug}},
}

FULL_PLAN = Plan(
    PlanKind.FULL,
    parse_version("1.33.0"),
    parse_version("1.32.2"),
    FULL,
)


@pytest.mark.parametrize(
    ("state", "number", "kind", "stages"),
    [
        (PullState.NONE, None, PlanKind.FULL, FULL),
        (PullState.OPEN, 9, PlanKind.RESUME_BUMP, FULL),
        (PullState.CLOSED, 9, PlanKind.BUMP_CLOSED, ()),
        (PullState.MERGED, 9, PlanKind.FULL, FULL),
    ],
)
def test_a_bump_already_proposed_is_resumed_or_refused(
    state: PullState,
    number: int | None,
    kind: PlanKind,
    stages: tuple[ReleaseStage, ...],
) -> None:
    found = plan.continue_bump(FULL_PLAN, state, number)
    assert (found.kind, found.stages) == (kind, stages)
    assert found.refused == (kind is PlanKind.BUMP_CLOSED)


def test_only_the_tags_or_versions_a_person_must_resolve_are_refused() -> None:
    assert plan.plan(
        parse_version("1.32.2"),
        parse_version("1.31.9"),
        plugin_tag=False,
        plain_tag=False,
    ).refused
    assert not plan.plan(
        parse_version("1.33.0"),
        parse_version("1.33.0"),
        plugin_tag=True,
        plain_tag=True,
    ).refused


def test_the_bump_changes_only_the_version() -> None:
    text = (
        '{\n  "name": "iglootools",\n  "version": "1.32.2",\n  "description": "x"\n}\n'
    )
    assert bumping.bump(text, parse_version("1.33.0")) == text.replace(
        "1.32.2",
        "1.33.0",
    )


def test_releases_are_cut_only_in_common(tmp_path: Path) -> None:
    with pytest.raises(releasing.WrongRepositoryError) as raised:
        releasing.release(
            tmp_path,
            GitHub("t"),
            Repository("iglootools", "nbkp"),
            parse_version("1.33.0"),
            Plan(PlanKind.FULL, parse_version("1.33.0"), parse_version("1.32.2"), FULL),
            report=print,
            sleep=lambda _seconds: None,
            now=lambda: 0.0,
        )
    assert raised.value.repository == Repository("iglootools", "nbkp")


def test_an_open_bump_is_waited_for_and_not_pushed_again(tmp_path: Path) -> None:
    def github(
        method: str,
        url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        match (method, url.removeprefix(f"https://api.github.com/repos/{COMMON.slug}")):
            case ("GET", ""):
                return 200, b'{"default_branch": "main"}'
            case ("GET", "/pulls/9"):
                # Closed since the plan was made, so the wait ends at once.
                return 200, json.dumps(CLOSED_BUMP).encode()
            case ("GET", path) if path.endswith("/status"):
                return 200, b'{"statuses": []}'
            case ("GET", path) if "/check-runs" in path:
                return 200, b'{"check_runs": []}'
            case ("GET", path) if "/rules/" in path:
                return 200, b"[]"
            case call:
                raise UnexpectedCallError(call)

    tools = FakeTagging()
    events: list[release_events.ReleaseEvent] = []
    outcome = releasing.release(
        tmp_path,
        GitHub("t", transport=github),
        COMMON,
        parse_version("1.33.0"),
        plan.continue_bump(FULL_PLAN, PullState.OPEN, 9),
        report=events.append,
        sleep=lambda _seconds: None,
        now=lambda: 0.0,
        run=tools,
    )
    assert (outcome.pull_number, outcome.released) == (9, False)
    assert events == [Opened(COMMON, 9, resumed=True)]
    assert tools.commands == []


class FakeTagging:
    def __init__(self, plain_commit: str = "c1") -> None:
        self.plain_commit = plain_commit
        self.commands: list[list[str]] = []
        self.directories: list[Path] = []

    def ran_in(self, directory: Path) -> list[list[str]]:
        """Return the commands run in *directory*."""
        return [
            command
            for command, where in zip(self.commands, self.directories, strict=True)
            if where == directory
        ]

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        self.directories.append(directory)
        if list(command[:2]) == ["git", "rev-parse"]:
            commit = self.plain_commit if command[2].startswith("v") else "c1"
            return subprocess.CompletedProcess(command, 0, f"{commit}\n", "")
        if list(command[:2]) == ["git", "log"]:
            return subprocess.CompletedProcess(command, 0, "b1\n", "")
        return subprocess.CompletedProcess(command, 0, "", "")


def test_the_plugin_tag_is_made_by_claude(tmp_path: Path) -> None:
    tools = FakeTagging()
    tagging.plugin_tag(tmp_path, run=tools)
    assert tools.commands == [
        ["claude", "plugin", "validate", "."],
        ["claude", "plugin", "tag", "--push", "-m", "Release %s"],
    ]


def test_the_plain_tag_goes_on_the_plugin_tag_s_commit(tmp_path: Path) -> None:
    tools = FakeTagging()
    reports: list[release_events.ReleaseEvent] = []
    tagging.plain_tag(
        tmp_path,
        parse_version("1.33.0"),
        report=reports.append,
        run=tools,
    )
    assert tools.commands[:3] == [
        ["git", "fetch", "-q", "--tags"],
        [
            "git",
            "tag",
            "-a",
            "v1.33.0",
            "-m",
            "Release 1.33.0",
            "iglootools--v1.33.0^{}",
        ],
        ["git", "push", "-q", "origin", "v1.33.0"],
    ]
    assert reports == [release_events.Tagged("iglootools--v1.33.0", "v1.33.0")]


def test_tags_naming_different_commits_are_an_error(tmp_path: Path) -> None:
    with pytest.raises(tagging.TagMismatchError) as raised:
        tagging.plain_tag(
            tmp_path,
            parse_version("1.33.0"),
            report=print,
            run=FakeTagging(plain_commit="c2"),
        )
    assert (raised.value.plain_tag, raised.value.plugin_tag) == (
        "v1.33.0",
        "iglootools--v1.33.0",
    )


def _dirs(tmp_path: Path) -> worktree.MakeDirFn:
    def make(prefix: str) -> Path:
        path = tmp_path / f"{prefix}x"
        path.mkdir()
        return path

    return make


def _plugin_json(version: str) -> str:
    return f'{{\n  "name": "iglootools",\n  "version": "{version}"\n}}\n'


class TestPushBump:
    def _with_plugin_json(self, clone: Path) -> None:
        # push_bump commits itself; the clone's own identity, which its worktrees
        # share, keeps it from depending on the developer's or the runner's.
        git(clone, "config", "user.name", "t")
        git(clone, "config", "user.email", "t@t")
        (clone / ".claude-plugin").mkdir()
        (clone / plan.PLUGIN_JSON).write_text(_plugin_json("1.32.2"))
        git(clone, "add", str(plan.PLUGIN_JSON))
        git(clone, "commit", "-qm", "v")
        git(clone, "push", "-q", "origin", "main")

    def test_the_bump_is_pushed_and_the_checkout_left_as_it_is(
        self,
        clone: Path,
        tmp_path: Path,
    ) -> None:
        self._with_plugin_json(clone)
        git(clone, "switch", "-q", "-c", "feat/elsewhere")
        (clone / "notes.txt").write_text("work in progress")
        branch = plan.bump_branch(parse_version("1.33.0"))
        bumping.push_bump(
            clone,
            "main",
            parse_version("1.33.0"),
            make_dir_fn=_dirs(tmp_path),
        )
        pushed = git(clone, "show", f"origin/{branch}:{plan.PLUGIN_JSON}")
        assert pushed == _plugin_json("1.33.0")
        assert git(clone, "branch", "--show-current").strip() == "feat/elsewhere"
        assert (clone / "notes.txt").read_text() == "work in progress"
        assert len(git(clone, "worktree", "list").splitlines()) == 1

    def test_a_branch_an_earlier_run_left_is_continued(
        self,
        clone: Path,
        tmp_path: Path,
    ) -> None:
        self._with_plugin_json(clone)
        version = parse_version("1.33.0")
        for attempt in ("first", "second"):
            (tmp_path / attempt).mkdir()
            bumping.push_bump(
                clone,
                "main",
                version,
                make_dir_fn=_dirs(tmp_path / attempt),
            )
        ahead = f"origin/main..origin/{plan.bump_branch(version)}"
        assert git(clone, "rev-list", "--count", ahead).strip() == "1"

    def test_it_runs_from_a_worktree_while_another_checkout_holds_main(
        self,
        clone: Path,
        tmp_path: Path,
    ) -> None:
        self._with_plugin_json(clone)
        linked = tmp_path / "linked"
        git(clone, "worktree", "add", "-q", "--detach", str(linked))
        branch = plan.bump_branch(parse_version("1.33.0"))
        bumping.push_bump(
            linked,
            "main",
            parse_version("1.33.0"),
            make_dir_fn=_dirs(tmp_path),
        )
        assert git(clone, "ls-remote", "--heads", "origin", branch) != ""
        assert git(clone, "branch", "--show-current").strip() == "main"


class TestTagRelease:
    def test_what_merges_after_the_bump_is_not_tagged(
        self,
        clone: Path,
        tmp_path: Path,
    ) -> None:
        git(clone, "config", "user.name", "t")
        git(clone, "config", "user.email", "t@t")
        manifest = clone / plan.PLUGIN_JSON
        manifest.parent.mkdir()
        manifest.write_text(_plugin_json("1.32.2"))
        git(clone, "add", str(plan.PLUGIN_JSON))
        git(clone, "commit", "-qm", "v")
        git(clone, "switch", "-q", "-c", "chore/release-1.33.0")
        manifest.write_text(_plugin_json("1.33.0"))
        git(clone, "commit", "-qam", "chore: release 1.33.0")
        git(clone, "switch", "-q", "main")
        git(clone, "merge", "-q", "--no-ff", "-m", "merge", "chore/release-1.33.0")
        bump = git(clone, "rev-parse", "HEAD").strip()
        # plugin.json itself changes again, but not its version.
        manifest.write_text(_plugin_json("1.33.0").replace("iglootools", "renamed"))
        git(clone, "commit", "-qam", "later")
        git(clone, "push", "-q", "origin", "main")
        tagged: list[str] = []

        def run(
            command: Sequence[str],
            directory: Path,
        ) -> subprocess.CompletedProcess[str]:
            if command[0] == "claude":
                tagged.append(git(directory, "rev-parse", "HEAD").strip())
                return subprocess.CompletedProcess(command, 0, "", "")
            return capture(command, directory)

        tagging.tag_release(
            clone,
            "main",
            parse_version("1.33.0"),
            (ReleaseStage.PLUGIN_TAG,),
            report=lambda _event: None,
            run=run,
            make_dir_fn=_dirs(tmp_path),
        )
        assert set(tagged) == {bump}

    def test_the_tags_are_made_in_a_worktree_at_the_merged_bump(
        self,
        tmp_path: Path,
    ) -> None:
        tools = FakeTagging()
        root, work = tmp_path / "checkout", tmp_path / "iglootools-release-tags-x"
        root.mkdir()
        tagging.tag_release(
            root,
            "main",
            parse_version("1.33.0"),
            (ReleaseStage.PLUGIN_TAG, ReleaseStage.PLAIN_TAG),
            report=lambda _event: None,
            run=tools,
            make_dir_fn=_dirs(tmp_path),
        )
        assert [c for c in tools.ran_in(root) if c[1] != "log"] == [
            ["git", "fetch", "-q", "origin", "main"],
            ["git", "worktree", "add", "-q", "--detach", str(work), "b1"],
            ["git", "worktree", "remove", "--force", str(work)],
        ]
        assert ["claude", "plugin", "tag", "--push", "-m", "Release %s"] in (
            tools.ran_in(work)
        )
        assert ["git", "push", "-q", "origin", "v1.33.0"] in tools.ran_in(work)

    def test_a_release_with_no_tag_left_makes_no_worktree(self, tmp_path: Path) -> None:
        tools = FakeTagging()
        tagging.tag_release(
            tmp_path,
            "main",
            parse_version("1.33.0"),
            (ReleaseStage.BUMP,),
            report=lambda _event: None,
            run=tools,
            make_dir_fn=_dirs(tmp_path),
        )
        assert tools.commands == []
