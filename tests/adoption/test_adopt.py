import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from iglootools.adoption import adopt
from iglootools.adoption.adopt import OutcomeKind, Result, Start
from iglootools.adoption.callers import AdditionKind
from iglootools.adoption.toolrenames import MINIMUM_MISE
from iglootools.build.locks import Lock
from iglootools.git.local import GitStepError, GitStepFailureKind
from iglootools.git.worktree import FastForward, FastForwardAction
from iglootools.github.client import GitHub, Repository
from iglootools.kebab import kebab
from iglootools.projectsetup.rules import SetupRule
from iglootools.pullrequests.events import Branched, Opened, Pushed
from iglootools.versions import CommitSha, parse_version
from tests.conftest import UnexpectedCallError, commit, git

REPO = Repository("iglootools", "nbkp")
SHA = CommitSha("b" * 40)
OLD = "a" * 40
BRANCH = "chore/iglootools-1.33.1"


@pytest.mark.parametrize(
    ("local_branch", "remote_branch", "start"),
    [
        (False, False, Start.NEW),
        (True, False, Start.LOCAL),
        (False, True, Start.REMOTE),
        (True, True, Start.REMOTE),
    ],
)
def test_a_run_picks_up_from_the_branch_an_earlier_run_left(
    *,
    local_branch: bool,
    remote_branch: bool,
    start: Start,
) -> None:
    assert (
        adopt.where_to_start(local_branch=local_branch, remote_branch=remote_branch)
        == start
    )


class FakeGitHub:
    def __init__(self, pulls: list[dict[str, object]] | None = None) -> None:
        self.pulls = pulls or []
        self.opened: dict[str, str] = {}

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com")
        if (method, path) == ("GET", "/repos/iglootools/nbkp"):
            return 200, b'{"default_branch": "main"}'
        if method == "GET" and path.startswith("/repos/iglootools/nbkp/pulls?"):
            assert f"head=iglootools:{BRANCH}" in path
            return 200, json.dumps(self.pulls).encode()
        if (method, path) == ("POST", "/repos/iglootools/nbkp/pulls"):
            self.opened = json.loads(body or b"{}")
            return 201, b'{"number": 42}'
        raise UnexpectedCallError((method, path))


class FakeTools:
    """Fake git and uv on a project whose files the test writes; record each command."""

    def __init__(
        self,
        *,
        status: str = "",
        local_branch: bool = False,
        remote_branch: bool = False,
        hijacked: str | None = None,
        rewritten: str = "",
        failing: Sequence[str] = (),
    ) -> None:
        self.rewritten = rewritten
        self.failing = failing
        self.status = status
        self.local_branch = local_branch
        self.remote_branch = remote_branch
        self.hijacked = hijacked
        self.current = "main"
        self.commands: list[list[str]] = []
        self.directories: list[tuple[list[str], Path]] = []

    def ran_in(self, directory: Path) -> list[list[str]]:
        """Return the commands run in *directory*."""
        return [command for command, where in self.directories if where == directory]

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        self.directories.append((list(command), directory))
        match list(command):
            case ["git", "status", "--porcelain"]:
                return subprocess.CompletedProcess(command, 0, self.status, "")
            case ["git", "switch", *_, branch] | ["git", "switch", *_, branch, _]:
                self.current = branch.removeprefix("origin/")
                return subprocess.CompletedProcess(command, 0, "", "")
            case ["git", "branch", "--show-current"]:
                current = self.hijacked if self.hijacked is not None else self.current
                return subprocess.CompletedProcess(command, 0, f"{current}\n", "")
            case ["git", "show-ref", *_]:
                return subprocess.CompletedProcess(
                    command,
                    0 if self.local_branch else 1,
                    "",
                    "",
                )
            case ["git", "ls-remote", "--heads", "origin", _]:
                out = f"{OLD}\trefs/heads/{BRANCH}\n" if self.remote_branch else ""
                return subprocess.CompletedProcess(command, 0, out, "")
            case ["git", "ls-files", "-z"]:
                names = [
                    p.relative_to(directory).as_posix()
                    for p in directory.rglob("*")
                    if p.is_file()
                ]
                return subprocess.CompletedProcess(command, 0, "\0".join(names), "")
            case ["git", "diff", "--cached", "--quiet"]:
                return subprocess.CompletedProcess(command, 1, "", "")
            case ["git", "diff", "--name-only", "-z"]:
                return subprocess.CompletedProcess(command, 0, self.rewritten, "")
            case [*_, "mise", "run", task] if task in self.failing:
                return subprocess.CompletedProcess(command, 1, "", "no such file\n")
            case _:
                return subprocess.CompletedProcess(command, 0, "", "")


def _project(tmp_path: Path, version: str = "1.33.0") -> Path:
    (tmp_path / "renovate.json").write_text(
        f'"github>iglootools/common//renovate/base#v{version}"\n',
    )
    (tmp_path / "uv.lock").write_text("lock")
    return tmp_path


def _adopt(
    root: Path,
    github: FakeGitHub,
    tools: FakeTools,
    events: list[adopt.AdoptEvent],
    *,
    workplace: adopt.Workplace = adopt.IN_WORKTREE,
    worktree_dir: Path | None = None,
) -> adopt.Outcome:
    def make_dir(_prefix: str) -> Path:
        # The fake git adds no files: unless the test separates them, the project
        # directory stands in for the worktree too.
        return worktree_dir or root

    return adopt.adopt(
        root,
        GitHub("t", transport=github),
        REPO,
        parse_version("1.33.1"),
        SHA,
        merge_it=False,
        report=events.append,
        sleep=lambda _seconds: None,
        now=lambda: 0.0,
        run=tools,
        run_task=tools,
        workplace=workplace,
        make_dir_fn=make_dir,
    )


def test_a_first_run_branches_moves_locks_pushes_and_opens(tmp_path: Path) -> None:
    root = _project(tmp_path)
    github, tools = FakeGitHub(), FakeTools()
    events: list[adopt.AdoptEvent] = []
    outcome = _adopt(root, github, tools, events)
    assert outcome == adopt.Outcome(Result.OPENED, OutcomeKind.NOT_MERGED, 42)
    assert events == [
        Branched(BRANCH),
        adopt.FileChanged(Path("renovate.json"), 1, 0),
        adopt.FileAdded(
            Path(".github/workflows/uv-dependency-submission.yml"),
            AdditionKind.GENERATED_WORKFLOW,
        ),
        adopt.Locking(Lock.UV),
        Pushed(BRANCH),
        Opened(REPO, 42),
    ]
    assert "v1.33.1" in (root / "renovate.json").read_text()
    assert ["git", "switch", "-q", "-c", BRANCH] in tools.commands
    added = [".github/workflows/uv-dependency-submission.yml", "renovate.json"]
    assert ["git", "add", "--", *added, "uv.lock"] in tools.commands
    assert ["git", "push", "-q", "-u", "origin", BRANCH] in tools.commands
    assert github.opened["head"] == BRANCH
    assert github.opened["base"] == "main"


def test_a_merged_pull_request_means_nothing_left_to_do(tmp_path: Path) -> None:
    github = FakeGitHub(
        [{"number": 9, "state": "closed", "merged_at": "2026-11-22T00:00:00Z"}],
    )
    tools = FakeTools()
    outcome = _adopt(_project(tmp_path), github, tools, [])
    assert outcome == adopt.Outcome(Result.UP_TO_DATE, OutcomeKind.ALREADY_MERGED, 9)
    assert not [
        c for c in tools.commands if c[:2] in (["git", "switch"], ["git", "push"])
    ]


def test_a_pull_request_closed_without_merging_is_refused(tmp_path: Path) -> None:
    github = FakeGitHub([{"number": 9, "state": "closed", "merged_at": None}])
    outcome = _adopt(_project(tmp_path), github, FakeTools(), [])
    assert outcome == adopt.Outcome(
        Result.REFUSED,
        OutcomeKind.CLOSED_UNMERGED,
        9,
        branch=BRANCH,
    )


def test_an_open_pull_request_is_resumed_without_touching_the_branch(
    tmp_path: Path,
) -> None:
    github = FakeGitHub([{"number": 9, "state": "open", "merged_at": None}])
    tools = FakeTools()
    events: list[adopt.AdoptEvent] = []
    outcome = _adopt(_project(tmp_path), github, tools, events)
    assert outcome == adopt.Outcome(Result.OPENED, OutcomeKind.NOT_MERGED, 9)
    assert events == [Opened(REPO, 9, resumed=True)]
    assert not [
        c for c in tools.commands if c[:2] in (["git", "switch"], ["git", "push"])
    ]


def test_a_branch_pushed_by_an_earlier_run_is_continued(tmp_path: Path) -> None:
    tools = FakeTools(remote_branch=True)
    outcome = _adopt(_project(tmp_path), FakeGitHub(), tools, [])
    assert outcome.result == Result.OPENED
    assert ["git", "fetch", "-q", "origin", BRANCH] in tools.commands
    assert ["git", "switch", "-q", "-C", BRANCH, f"origin/{BRANCH}"] in tools.commands


def test_a_project_already_on_a_newer_release_is_not_moved_back(tmp_path: Path) -> None:
    tools = FakeTools()
    outcome = _adopt(_project(tmp_path, version="1.34.0"), FakeGitHub(), tools, [])
    assert outcome == adopt.Outcome(
        Result.REFUSED,
        OutcomeKind.NEWER_PIN,
        version=parse_version("1.34.0"),
    )
    assert not [c for c in tools.commands if c[:2] == ["git", "push"]]


def test_a_checkout_switched_away_mid_run_is_neither_committed_nor_pushed(
    tmp_path: Path,
) -> None:
    tools = FakeTools(hijacked="chore/nuxt")
    with pytest.raises(GitStepError) as raised:
        _adopt(_project(tmp_path), FakeGitHub(), tools, [])
    assert (raised.value.kind, raised.value.branch, raised.value.current) == (
        GitStepFailureKind.SWITCHED_BRANCH,
        BRANCH,
        "chore/nuxt",
    )
    assert not [
        c for c in tools.commands if c[:2] in (["git", "commit"], ["git", "push"])
    ]


class TestInWorktree:
    """The work happens in a worktree, and the checkout is left alone."""

    def _checkout_and_worktree(self, tmp_path: Path) -> tuple[Path, Path]:
        # The fake git adds no files, so the worktree directory starts as a copy.
        (tmp_path / "checkout").mkdir()
        (tmp_path / "worktree").mkdir()
        return _project(tmp_path / "checkout"), _project(tmp_path / "worktree")

    def test_the_pins_move_in_the_worktree_and_the_checkout_is_untouched(
        self,
        tmp_path: Path,
    ) -> None:
        root, work = self._checkout_and_worktree(tmp_path)
        tools = FakeTools(status="?? notes.txt\n")
        outcome = _adopt(
            root,
            FakeGitHub(),
            tools,
            [],
            workplace=adopt.IN_WORKTREE,
            worktree_dir=work,
        )
        assert outcome.result == Result.OPENED
        assert "v1.33.1" in (work / "renovate.json").read_text()
        assert "v1.33.0" in (root / "renovate.json").read_text()
        assert tools.ran_in(root) == [
            ["git", "fetch", "-q", "origin", "main"],
            ["git", "worktree", "add", "-q", "--detach", str(work), "origin/main"],
            ["git", "worktree", "remove", "--force", str(work)],
        ]
        assert ["git", "switch", "-q", "-c", BRANCH] in tools.ran_in(work)
        assert ["git", "push", "-q", "-u", "origin", BRANCH] in tools.ran_in(work)

    def test_uv_lock_runs_with_the_worktree_trusted_by_mise(
        self,
        tmp_path: Path,
    ) -> None:
        root, work = self._checkout_and_worktree(tmp_path)
        tools = FakeTools()
        _adopt(
            root,
            FakeGitHub(),
            tools,
            [],
            workplace=adopt.IN_WORKTREE,
            worktree_dir=work,
        )
        assert [
            "env",
            f"MISE_TRUSTED_CONFIG_PATHS={work}",
            "mise",
            "exec",
            "--",
            "uv",
            "lock",
            "--upgrade-package",
            "iglootools",
        ] in tools.ran_in(work)

    def test_a_failure_in_the_worktree_removes_it(self, tmp_path: Path) -> None:
        root, work = self._checkout_and_worktree(tmp_path)
        tools = FakeTools(hijacked="chore/nuxt")
        with pytest.raises(GitStepError) as raised:
            _adopt(
                root,
                FakeGitHub(),
                tools,
                [],
                workplace=adopt.IN_WORKTREE,
                worktree_dir=work,
            )
        assert ["git", "worktree", "remove", "--force", str(work)] in tools.commands
        assert not isinstance(raised.value, adopt.KeptWorktreeError)

    def test_a_failure_keeps_the_worktree_when_asked(self, tmp_path: Path) -> None:
        root, work = self._checkout_and_worktree(tmp_path)
        tools = FakeTools(hijacked="chore/nuxt")
        with pytest.raises(adopt.KeptWorktreeError) as raised:
            _adopt(
                root,
                FakeGitHub(),
                tools,
                [],
                workplace=adopt.Workplace(keep_worktree=True),
                worktree_dir=work,
            )
        assert not [c for c in tools.commands if c[:3] == ["git", "worktree", "remove"]]
        assert raised.value.path == work
        assert isinstance(raised.value.error, GitStepError)
        assert raised.value.__cause__ is raised.value.error

    def test_an_open_pull_request_is_resumed_without_a_worktree(
        self,
        tmp_path: Path,
    ) -> None:
        github = FakeGitHub([{"number": 9, "state": "open", "merged_at": None}])
        tools = FakeTools()
        outcome = _adopt(
            _project(tmp_path),
            github,
            tools,
            [],
            workplace=adopt.IN_WORKTREE,
        )
        assert outcome.pull_number == 9
        assert not [c for c in tools.commands if c[:2] == ["git", "worktree"]]


def test_the_preview_plans_a_new_branch_with_each_file_it_would_change(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    tools = FakeTools()
    workplace = adopt.Workplace(keep_worktree=True)
    found = adopt.preview(
        root,
        GitHub("t", transport=FakeGitHub()),
        REPO,
        adopt.plan(root, parse_version("1.33.1"), SHA, run=tools),
        merge_it=True,
        update_plugin=False,
        workplace=workplace,
        run=tools,
    )
    assert found == adopt.Preview(
        adopt.PreviewKind.CHANGE,
        parse_version("1.33.1"),
        BRANCH,
        merge_it=True,
        update_plugin=False,
        workplace=workplace,
        start=Start.NEW,
        moves=(
            adopt.FileChanged(Path("renovate.json"), 1, 0),
            adopt.FileAdded(
                Path(".github/workflows/uv-dependency-submission.yml"),
                AdditionKind.GENERATED_WORKFLOW,
            ),
        ),
        locks=(Lock.UV,),
    )


def test_the_preview_of_an_open_pull_request_resumes_it(tmp_path: Path) -> None:
    root = _project(tmp_path)
    github = FakeGitHub([{"number": 9, "state": "open", "merged_at": None}])
    found = adopt.preview(
        root,
        GitHub("t", transport=github),
        REPO,
        adopt.plan(root, parse_version("1.33.1"), SHA, run=FakeTools()),
        merge_it=True,
        update_plugin=True,
        run=FakeTools(),
    )
    assert (found.kind, found.pull_number) == (adopt.PreviewKind.RESUME, 9)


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
        said = adopt.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            adopt.IN_WORKTREE,
            branch_deleted=True,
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
        said = adopt.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            adopt.IN_WORKTREE,
            branch_deleted=True,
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
        said = adopt.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            adopt.IN_WORKTREE,
            branch_deleted=True,
        )
        assert said == FastForward(FastForwardAction.HAS_CHANGES, clone)
        assert git(clone, "rev-parse", "main") == before

    def test_skip_fast_forward_leaves_main_and_says_nothing(self, clone: Path) -> None:
        _merged_on_origin(clone, BRANCH)
        before = git(clone, "rev-parse", "main")
        said = adopt.tidy_after_merge(
            clone,
            BRANCH,
            "main",
            adopt.Workplace(skip_fast_forward=True),
            branch_deleted=True,
        )
        assert said is None
        assert git(clone, "rev-parse", "main") == before
        assert BRANCH not in git(clone, "branch")


def test_adopting_renames_the_commands_the_release_renamed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    task = 'run = "uv run --no-sync iglootools common check-pins"'
    (root / "mise.toml").write_text(f"[tasks.lint-common-pins]\n{task}\n")
    tools = FakeTools()
    found = adopt.plan(root, parse_version("1.33.1"), SHA, run=tools)
    assert {
        path.name: (rewritten.changed, rewritten.renamed)
        for path, rewritten in found.files.items()
    } == {"mise.toml": (0, 1), "renovate.json": (1, 0)}
    assert "iglootools repo lint-common-pins" in found.files[root / "mise.toml"].text
    planned = adopt.preview(
        root,
        GitHub("t", transport=FakeGitHub()),
        REPO,
        found,
        merge_it=False,
        update_plugin=False,
        run=tools,
    )
    assert adopt.FileChanged(Path("mise.toml"), 0, 1) in planned.moves


def test_adopting_makes_the_fixes_of_the_setup_rules(tmp_path: Path) -> None:
    root = _project(tmp_path)
    common = "https://raw.githubusercontent.com/iglootools/common"
    (root / "mise.toml").write_text(f'x = "{common}/v1.33.0/mise/lint.toml"\n')
    tools = FakeTools()
    found = adopt.plan(root, parse_version("1.33.1"), SHA, run=tools)
    [ignored] = [path for path in found.fixes.changed if path == Path(".gitignore")]
    planned = adopt.preview(
        root,
        GitHub("t", transport=FakeGitHub()),
        REPO,
        found,
        merge_it=False,
        update_plugin=False,
        run=tools,
    )
    assert adopt.FileFixed(ignored, (SetupRule.GITIGNORE_ENTRY,)) in planned.moves

    events: list[adopt.AdoptEvent] = []
    _adopt(root, FakeGitHub(), tools, events)
    assert adopt.FileFixed(ignored, (SetupRule.GITIGNORE_ENTRY,)) in events
    assert (root / ignored).read_text() == found.fixes.files[ignored]
    [add] = [c for c in tools.commands if c[:2] == ["git", "add"]]
    assert ".gitignore" in add
    [message] = [c[-1] for c in tools.commands if c[:2] == ["git", "commit"]]
    assert f"- {kebab(SetupRule.GITIGNORE_ENTRY)}" in message


def test_a_fix_keeps_the_pins_adopting_moved(tmp_path: Path) -> None:
    mise = tmp_path / "mise.toml"
    mise.write_text("[tools]\n")
    fixes = adopt.plan_setup_fixes(
        tmp_path,
        {mise: "[tools]\n# moved\n"},
        run=FakeTools(),
    )
    assert "# moved" in fixes.files[Path("mise.toml")]


def test_a_malformed_project_is_adopted_without_fixes(tmp_path: Path) -> None:
    (tmp_path / "mise.toml").write_text("[tools\n")
    assert adopt.plan_setup_fixes(tmp_path, {}, run=FakeTools()).changed == ()


def test_the_pull_request_lists_what_adopting_could_not_correct(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "mise.toml").write_text(
        '[tasks.typecheck]\nrun = "ty check"\n',
    )
    github = FakeGitHub()
    _adopt(root, github, FakeTools(), [])
    left = adopt.plan_setup_fixes(root, {}, run=FakeTools()).left
    assert SetupRule.BARE_TOOL in {finding.rule for finding in left}
    assert github.opened["body"] == adopt.pull_body(parse_version("1.33.1"), left)
    assert "- [ ] `bare-tool` in `mise.toml:" in github.opened["body"]


def test_the_pull_request_of_a_compliant_project_says_only_what_moved() -> None:
    assert adopt.pull_body(parse_version("1.33.1"), []) == (
        "Moves every pin on iglootools/common to 1.33.1."
    )


def test_adopting_carries_a_renamed_tool_with_its_config_and_lock(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    (root / "mise.toml").write_text(
        '[tools]\njactionlint = "2.6.0"\n\n[settings]\nlockfile = true\n',
    )
    (root / "mise.lock").write_text("lock")
    (root / ".github").mkdir()
    (root / ".github/jactionlint.yaml").write_text("ignores: []\n")
    tools, events = FakeTools(), list[adopt.AdoptEvent]()
    old, new = Path(".github/jactionlint.yaml"), Path(".github/arbitre.yaml")
    found = adopt.plan(root, parse_version("1.33.1"), SHA, run=tools)
    planned = adopt.preview(
        root,
        GitHub("t", transport=FakeGitHub()),
        REPO,
        found,
        merge_it=False,
        update_plugin=False,
        run=tools,
    )
    assert planned.locks == (Lock.MISE, Lock.UV)
    assert adopt.ConfigMoved(old, new) in planned.moves

    _adopt(root, FakeGitHub(), tools, events)
    assert 'arbitre = "3.1.0"' in (root / "mise.toml").read_text()
    assert (root / new).read_text() == "ignores: []\n"
    assert not (root / old).exists()
    assert events.index(adopt.Locking(Lock.MISE)) < events.index(
        adopt.Locking(Lock.UV),
    )
    [add] = [c for c in tools.commands if c[:2] == ["git", "add"]]
    assert {str(old), str(new), "mise.toml", "mise.lock", "uv.lock"} <= set(add)
    [locking] = [c for c in tools.commands if c[-2:] == ["mise", "lock"]]
    assert "MISE_PYTHON_VERSION" in locking


def test_adopting_raises_only_a_mise_pin_the_release_cannot_use(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    marker = "# renovate: datasource=github-releases depName=jdx/mise"
    workflow = root / ".github/workflows/preflight.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text(f"with:\n  {marker}\n  version: 2026.9.0\n")
    found = adopt.plan(root, parse_version("1.33.1"), SHA, run=FakeTools())
    assert found.files[workflow].changed == 1
    assert f"version: {MINIMUM_MISE}\n" in found.files[workflow].text


GENERATING = '[tasks.fmt]\nrun = "true"\n\n[tasks.gen]\nrun = "true"\n'


def test_adopting_ends_with_the_project_s_generators_and_formatters(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    (root / "mise.toml").write_text(GENERATING)
    tools = FakeTools(rewritten="docs/cli.md\0README.md\0")
    events: list[adopt.AdoptEvent] = []
    _adopt(root, FakeGitHub(), tools, events)
    trust = ["env", f"MISE_TRUSTED_CONFIG_PATHS={root}"]
    gen, fmt = ([*trust, "mise", "run", task] for task in ("gen", "fmt"))
    [locking] = [c for c in tools.commands if "--upgrade-package" in c]
    ran = [tools.commands.index(command) for command in (locking, gen, fmt)]
    assert ran == sorted(ran)
    assert events.index(adopt.Locking(Lock.UV)) < events.index(adopt.RunningTask("gen"))
    [add] = [c for c in tools.commands if c[:2] == ["git", "add"]]
    assert {"docs/cli.md", "README.md", "renovate.json"} <= set(add)


def test_a_failed_generator_is_told_and_does_not_stop_the_adopt(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    (root / "mise.toml").write_text(GENERATING)
    github, events = FakeGitHub(), list[adopt.AdoptEvent]()
    outcome = _adopt(root, github, FakeTools(failing=["gen"]), events)
    assert outcome.result == Result.OPENED
    assert adopt.TaskFailed("gen", "no such file") in events
    assert adopt.RunningTask("fmt") in events
    assert "`mise run gen` failed" in github.opened["body"]
    assert "`mise run fmt` failed" not in github.opened["body"]


def test_a_project_without_readable_tasks_runs_none(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert adopt.plan(root, parse_version("1.33.1"), SHA, run=FakeTools()).tasks == ()
    (root / "mise.toml").write_text("[tasks\n")
    assert adopt.plan(root, parse_version("1.33.1"), SHA, run=FakeTools()).tasks == ()
