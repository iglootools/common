import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

import pytest

from iglootools.foundation.process import capture
from iglootools.project.demo import publish
from iglootools.project.demo.publish import (
    Awaiting,
    Dispatched,
    PlanKind,
    PublishEvent,
    PublishPlan,
    PublishResult,
    Uploaded,
)
from iglootools.project.demo.upload import DemoError, DemoErrorKind, render_embed
from iglootools.projectfacts.metadata import Project, load_project
from iglootools.pullrequests.events import Opened, Pushed
from iglootools.services.github.client import GitHub, Json, Repository
from tests.conftest import UnexpectedCallError, git

REPO = Repository("iglootools", "nbkp")
SLUG = "/repos/iglootools/nbkp"
BRANCH = "docs/demo-v2.0.0"
OLD_URL = "https://asciinema.org/a/old"
NEW_URL = "https://asciinema.org/a/new"
TITLE = "nbkp v2.0.0 demo"
RELEASED = "2027-01-01T10:00:00Z"
AFTER = "2027-01-01T10:05:00Z"
PUBLISHED = {OLD_URL: "nbkp v1.0.0 demo", NEW_URL: TITLE}


def _run(
    run_id: int,
    *,
    status: str = "completed",
    conclusion: str | None = "success",
    branch: str = "main",
) -> dict[str, Json]:
    return {
        "id": run_id,
        "created_at": AFTER,
        "head_branch": branch,
        "display_title": "demo",
        "status": status,
        "conclusion": conclusion,
    }


def _artifact(
    run_id: int,
    *,
    expired: bool = False,
    created_at: str = AFTER,
) -> dict[str, Json]:
    return {
        "expired": expired,
        "created_at": created_at,
        "workflow_run": {"id": run_id},
    }


# iglootools: ignore=frozen-dataclass a fake whose state a test moves as GitHub's does
@dataclass
class FakeGitHub:
    """A repository released as v2.0.0, with the runs and artifacts a test gives it."""

    runs: dict[int, dict[str, Json]] = field(default_factory=dict[int, dict[str, Json]])
    artifacts: list[dict[str, Json]] = field(default_factory=list[dict[str, Json]])
    pulls: list[dict[str, Json]] = field(default_factory=list[dict[str, Json]])
    released: bool = True
    dispatch_reply: bytes = b'{"workflow_run_id": 99}'
    posted: dict[str, Json] = field(default_factory=dict[str, Json])

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        path, _, _query = unquote(url).partition(SLUG)[2].partition("?")
        if method == "POST":
            self.posted[path] = json.loads(body or b"{}")
            return self._post(path)
        return self._get(path)

    def _post(self, path: str) -> tuple[int, bytes]:
        match path:
            case "/pulls":
                return 201, b'{"number": 42}'
            case "/actions/workflows/demo.yml/dispatches":
                return 200, self.dispatch_reply
            case _:
                raise UnexpectedCallError(path)

    def _get(self, path: str) -> tuple[int, bytes]:
        match path.split("/")[1:]:
            case []:
                return _json({"default_branch": "main"})
            case ["releases", "latest"] if self.released:
                return _json({"tag_name": "v2.0.0", "created_at": RELEASED})
            case ["releases", "latest"]:
                return 404, b"{}"
            case ["pulls"]:
                return _json(self.pulls)
            case ["actions", "artifacts"]:
                return _json({"artifacts": self.artifacts})
            case ["actions", "workflows", "demo.yml", "runs"]:
                return _json({"workflow_runs": list(self.runs.values())})
            case ["actions", "runs", run_id]:
                return _json(self.runs[int(run_id)])
            case _:
                raise UnexpectedCallError(path)


def _json(value: Json) -> tuple[int, bytes]:
    return 200, json.dumps(value).encode()


class FakeTools:
    """Real git, a `gh` that downloads casts called *titles*, and a fake asciinema."""

    def __init__(self, titles: Mapping[str, str] | None = None) -> None:
        self.titles = titles or {}
        self.uploads = 0

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        match list(command):
            case ["git", *_]:
                return capture(command, directory)
            case ["gh", "run", "download", run_id, *_, destination]:
                header = json.dumps({"title": self.titles.get(run_id, TITLE)})
                (Path(destination) / "demo.cast").write_text(header, encoding="utf-8")
                return subprocess.CompletedProcess(command, 0, "", "")
            case ["asciinema", "upload", _]:
                self.uploads += 1
                return subprocess.CompletedProcess(command, 0, f"At {NEW_URL}\n", "")
            case _:
                raise UnexpectedCallError(command)


@pytest.fixture
def nbkp(clone: Path) -> Project:
    """Push a project whose README shows the demo of an older release."""
    git(clone, "config", "user.name", "t")
    git(clone, "config", "user.email", "t@t")
    (clone / "pyproject.toml").write_text('[project]\nname = "nbkp"\n')
    _push_readme(clone, f"# nbkp\n\n{render_embed(OLD_URL)}\n")
    return load_project(clone)


def _push_readme(clone: Path, text: str, branch: str = "main") -> None:
    (clone / "README.md").write_text(text, encoding="utf-8")
    git(clone, "add", ".")
    git(clone, "commit", "-qm", "readme")
    git(clone, "push", "-q", "origin", f"HEAD:{branch}")


def _plan(
    project: Project,
    github: FakeGitHub,
    tools: FakeTools | None = None,
    published: Mapping[str, str] = PUBLISHED,
) -> PublishPlan:
    return publish.plan_publishing(
        project,
        GitHub("t", transport=github),
        REPO,
        fetch_title=published.get,
        run=tools or FakeTools(),
    )


def _publish(
    project: Project,
    github: FakeGitHub,
    tools: FakeTools,
    *,
    sleep: Callable[[float], None] = lambda _seconds: None,
) -> tuple[PublishResult, list[PublishEvent]]:
    """Plan, then carry the plan out up to the pull request."""
    events: list[PublishEvent] = []
    result = publish.publish(
        project,
        GitHub("t", transport=github),
        REPO,
        _plan(project, github, tools),
        merge_it=False,
        report=events.append,
        sleep=sleep,
        now=lambda: 0.0,
        run=tools,
    )
    return result, events


def _recorded(run_id: int = 7) -> FakeGitHub:
    return FakeGitHub(runs={run_id: _run(run_id)}, artifacts=[_artifact(run_id)])


class TestPlan:
    def test_a_release_the_readme_shows_is_not_published_again(
        self,
        nbkp: Project,
    ) -> None:
        _push_readme(nbkp.root, render_embed(NEW_URL))
        assert _plan(nbkp, _recorded()).kind == PlanKind.ALREADY_SHOWN

    def test_the_recording_kept_of_the_release_is_uploaded(self, nbkp: Project) -> None:
        plan = _plan(nbkp, _recorded())
        assert (plan.kind, plan.run_id) == (PlanKind.UPLOAD, "7")

    @pytest.mark.parametrize(
        "github",
        [
            FakeGitHub(),
            FakeGitHub({7: _run(7)}, [_artifact(7, expired=True)]),
            FakeGitHub({7: _run(7)}, [_artifact(7, created_at="2026-12-01T00:00:00Z")]),
            FakeGitHub({7: _run(7, conclusion="failure")}, [_artifact(7)]),
        ],
        ids=["none", "expired", "older", "failed"],
    )
    def test_a_release_with_no_usable_recording_is_recorded(
        self,
        nbkp: Project,
        github: FakeGitHub,
    ) -> None:
        assert _plan(nbkp, github).kind == PlanKind.RECORD

    def test_a_recording_of_another_version_is_not_used(self, nbkp: Project) -> None:
        tools = FakeTools({"7": "nbkp v2.0.1.dev3 demo"})
        assert _plan(nbkp, _recorded(), tools).kind == PlanKind.RECORD

    def test_a_run_in_flight_is_waited_for(self, nbkp: Project) -> None:
        running = _run(8, status="in_progress", conclusion=None)
        plan = _plan(nbkp, FakeGitHub({8: running}))
        assert (plan.kind, plan.run_id) == (PlanKind.WAIT, "8")

    def test_a_run_in_flight_on_another_branch_is_not(self, nbkp: Project) -> None:
        running = _run(8, status="queued", conclusion=None, branch="feat/x")
        assert _plan(nbkp, FakeGitHub({8: running})).kind == PlanKind.RECORD

    @pytest.mark.parametrize(
        ("state", "merged_at", "kind"),
        [
            ("open", None, PlanKind.RESUME),
            ("closed", AFTER, PlanKind.ALREADY_MERGED),
            ("closed", None, PlanKind.CLOSED_UNMERGED),
        ],
    )
    def test_an_earlier_pull_request_decides(
        self,
        nbkp: Project,
        state: str,
        merged_at: str | None,
        kind: PlanKind,
    ) -> None:
        github = _recorded()
        github.pulls = [{"number": 9, "state": state, "merged_at": merged_at}]
        plan = _plan(nbkp, github)
        assert (plan.kind, plan.pull_number) == (kind, 9)

    def test_a_branch_an_earlier_run_pushed_is_finished(self, nbkp: Project) -> None:
        _push_readme(nbkp.root, render_embed(NEW_URL), BRANCH)
        plan = _plan(nbkp, _recorded())
        assert (plan.kind, plan.url) == (PlanKind.FINISH_BRANCH, NEW_URL)

    def test_a_repository_without_a_release_is_an_error(self, nbkp: Project) -> None:
        with pytest.raises(DemoError) as raised:
            _plan(nbkp, FakeGitHub(released=False))
        assert raised.value.kind == DemoErrorKind.NO_RELEASE

    def test_a_readme_without_an_embed_is_an_error(self, nbkp: Project) -> None:
        _push_readme(nbkp.root, "# nbkp\n")
        with pytest.raises(DemoError) as raised:
            _plan(nbkp, _recorded())
        assert raised.value.kind == DemoErrorKind.NO_EMBED


class TestPublish:
    def test_the_link_is_pushed_and_the_checkout_is_left_alone(
        self,
        nbkp: Project,
    ) -> None:
        github, tools = _recorded(), FakeTools()
        before = git(nbkp.root, "rev-parse", "HEAD")
        result, events = _publish(nbkp, github, tools)
        assert (result.pull_number, result.succeeded) == (42, True)
        assert events == [Uploaded(NEW_URL), Pushed(BRANCH), Opened(REPO, 42)]
        assert render_embed(NEW_URL) in git(
            nbkp.root,
            "show",
            f"origin/{BRANCH}:README.md",
        )
        assert github.posted["/pulls"]["head"] == BRANCH
        assert git(nbkp.root, "rev-parse", "HEAD") == before
        assert git(nbkp.root, "status", "--porcelain") == ""

    def test_running_again_uploads_nothing_more(self, nbkp: Project) -> None:
        github, tools = _recorded(), FakeTools()
        _publish(nbkp, github, tools)
        # The pull request was not opened: the branch alone says what was done.
        _, finished = _publish(nbkp, github, tools)
        github.pulls = [{"number": 42, "state": "open", "merged_at": None}]
        _, resumed = _publish(nbkp, github, tools)
        assert finished == [Pushed(BRANCH), Opened(REPO, 42)]
        assert resumed == [Opened(REPO, 42, resumed=True)]
        assert tools.uploads == 1

    def test_a_closed_pull_request_is_refused(self, nbkp: Project) -> None:
        github, tools = _recorded(), FakeTools()
        github.pulls = [{"number": 9, "state": "closed", "merged_at": None}]
        result, events = _publish(nbkp, github, tools)
        assert (result.succeeded, events, tools.uploads) == (False, [], 0)

    def test_a_release_not_recorded_is_recorded_first(self, nbkp: Project) -> None:
        github, tools = FakeGitHub(), FakeTools()
        github.runs = {99: _run(99, branch="main")}
        _, events = _publish(nbkp, github, tools)
        assert events[:2] == [Dispatched("99", "v2.0.0"), Uploaded(NEW_URL)]
        posted = github.posted["/actions/workflows/demo.yml/dispatches"]
        assert (posted["ref"], posted["inputs"]) == ("main", {"tag": "v2.0.0"})

    def test_the_recording_a_run_in_flight_makes_is_used(self, nbkp: Project) -> None:
        running = _run(8, status="in_progress", conclusion=None)
        github, tools = FakeGitHub({8: running}), FakeTools()

        def finish(_seconds: float) -> None:
            github.runs[8] = _run(8)
            github.artifacts = [_artifact(8)]

        _, events = _publish(nbkp, github, tools, sleep=finish)
        assert events[:2] == [Awaiting("8"), Uploaded(NEW_URL)]

    def test_a_run_in_flight_that_recorded_nothing_is_followed_by_another(
        self,
        nbkp: Project,
    ) -> None:
        running = _run(8, status="in_progress", conclusion=None)
        github, tools = FakeGitHub({8: running, 99: _run(99)}), FakeTools()

        def finish(_seconds: float) -> None:
            github.runs[8] = _run(8)

        _, events = _publish(nbkp, github, tools, sleep=finish)
        assert events[:2] == [Awaiting("8"), Dispatched("99", "v2.0.0")]

    @pytest.mark.parametrize(
        ("github", "titles", "kind"),
        [
            (
                FakeGitHub({99: _run(99, conclusion="failure")}),
                {},
                DemoErrorKind.RUN_FAILED,
            ),
            (
                FakeGitHub({99: _run(99)}),
                {"99": "nbkp v1.0.0 demo"},
                DemoErrorKind.OTHER_RECORDING,
            ),
            (FakeGitHub(dispatch_reply=b""), {}, DemoErrorKind.RUN_NOT_NAMED),
        ],
        ids=["failed", "other-release", "unnamed"],
    )
    def test_nothing_is_uploaded_without_the_release_s_recording(
        self,
        nbkp: Project,
        github: FakeGitHub,
        titles: Mapping[str, str],
        kind: DemoErrorKind,
    ) -> None:
        tools = FakeTools(titles)
        with pytest.raises(DemoError) as raised:
            _publish(nbkp, github, tools)
        assert (raised.value.kind, tools.uploads) == (kind, 0)
