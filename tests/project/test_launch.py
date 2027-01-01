from collections.abc import Callable
from pathlib import Path

from iglootools.project.launch import clean_launch, publish_demo_launch, task_launch
from iglootools.projectfacts import tasks
from iglootools.workspace.run import RunOutcome, RunReason, RunReasonKind


def _tasks(*names: str) -> Callable[[Path], list[tasks.Task]]:
    def list_tasks(_root: Path) -> list[tasks.Task]:
        return [tasks.Task(name, "") for name in names]

    return list_tasks


def _locking(root: Path) -> Path:
    lock = '[[package]]\nname = "iglootools"\n'
    (root / "uv.lock").write_text(lock, encoding="utf-8")
    return root


def test_a_task_the_project_has_is_run_with_its_arguments(tmp_path: Path) -> None:
    launch = task_launch("preflight", ["--verbose"], list_tasks=_tasks("preflight"))
    assert launch(tmp_path) == ("mise", "run", "preflight", "--verbose")


def test_a_project_without_the_task_has_nothing_to_run(tmp_path: Path) -> None:
    launch = task_launch("preflight", [], list_tasks=_tasks("lint"))
    reason = RunReason(RunReasonKind.NO_SUCH_TASK, subject="preflight")
    assert launch(tmp_path) == reason
    assert reason.outcome == RunOutcome.SKIPPED


def test_clean_runs_through_the_iglootools_the_project_locks(tmp_path: Path) -> None:
    command = clean_launch(["--dry-run"])(_locking(tmp_path))
    assert command == (
        *("mise", "exec", "--", "uv", "run", "--no-sync", "iglootools"),
        *("repo", "project", "clean", "--dry-run"),
    )


def test_a_project_without_iglootools_is_not_cleaned(tmp_path: Path) -> None:
    assert clean_launch([])(tmp_path) == RunReason(RunReasonKind.NO_IGLOOTOOLS)


class TestPublishDemo:
    def _project(self, root: Path, *, script: bool) -> Path:
        (root / "pyproject.toml").write_text('[project]\nname = "x"\n')
        if script:
            (root / "demo").mkdir()
            (root / "demo/demo.sh").touch()
        return _locking(root)

    def test_a_project_with_a_demo_publishes_it_itself(self, tmp_path: Path) -> None:
        root = self._project(tmp_path, script=True)
        assert publish_demo_launch(["--dry-run"])(root) == (
            *("mise", "exec", "--", "uv", "run", "--no-sync", "iglootools"),
            *("repo", "demo", "publish", "--dry-run"),
        )

    def test_a_project_without_a_demo_is_skipped(self, tmp_path: Path) -> None:
        reason = publish_demo_launch([])(self._project(tmp_path, script=False))
        assert reason == RunReason(RunReasonKind.NO_DEMO)
        assert reason.outcome == RunOutcome.SKIPPED

    def test_a_project_without_iglootools_is_skipped(self, tmp_path: Path) -> None:
        reason = publish_demo_launch([])(tmp_path)
        assert reason == RunReason(RunReasonKind.NO_IGLOOTOOLS)
