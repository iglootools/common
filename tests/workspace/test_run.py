import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from iglootools.projectfacts import tasks
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.workspace import run
from iglootools.workspace.run import ProjectRun, RunOutcome, RunReason, RunReasonKind

NBKP = OrganizationRepository(
    "nbkp",
    archived=False,
    default_branch="main",
    ssh_url="",
    https_url="",
)


class FakeRun:
    """Write the given output to the log, and return the given status."""

    def __init__(self, status: int, output: str) -> None:
        self.status = status
        self.output = output
        self.commands: list[list[str]] = []

    def __call__(self, command: Sequence[str], _directory: Path, log: Path) -> int:
        self.commands.append(list(command))
        log.write_text(self.output, encoding="utf-8")
        return self.status


def _checkout(tmp_path: Path) -> Path:
    (tmp_path / "nbkp" / ".git").mkdir(parents=True)
    (tmp_path / "logs").mkdir()
    return tmp_path


def _tasks(*names: str) -> Callable[[Path], list[tasks.Task]]:
    def list_tasks(_root: Path) -> list[tasks.Task]:
        return [tasks.Task(name, "") for name in names]

    return list_tasks


def _run_in(workspace: Path, fake: FakeRun, launch: run.Launch) -> ProjectRun:
    clock = iter([10.0, 13.0])
    return run.run_in(
        workspace,
        NBKP,
        launch,
        workspace / "logs",
        run=fake,
        now=lambda: next(clock),
    )


def _task(*names: str) -> run.Launch:
    return run.task_launch("preflight", ["--verbose"], list_tasks=_tasks(*names))


def test_a_passing_command_is_timed_and_logged(tmp_path: Path) -> None:
    workspace = _checkout(tmp_path)
    fake = FakeRun(0, "ok\n")
    result = _run_in(workspace, fake, _task("preflight"))
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.PASSED,
        seconds=3.0,
        log=workspace / "logs" / "nbkp.log",
    )
    assert fake.commands == [["mise", "run", "preflight", "--verbose"]]


def test_a_failing_command_shows_the_end_of_its_log(tmp_path: Path) -> None:
    workspace = _checkout(tmp_path)
    output = "".join(f"line {n}\n" for n in range(30))
    result = _run_in(workspace, FakeRun(1, output), _task("preflight"))
    assert (result.outcome, result.reason) == (
        RunOutcome.FAILED,
        RunReason(RunReasonKind.EXITED, exit_status=1),
    )
    assert result.tail == [f"line {n}" for n in range(10, 30)]


def test_a_project_without_the_task_is_skipped(tmp_path: Path) -> None:
    fake = FakeRun(0, "")
    result = _run_in(_checkout(tmp_path), fake, _task("lint"))
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.SKIPPED,
        RunReason(RunReasonKind.NO_SUCH_TASK, subject="preflight"),
    )
    assert fake.commands == []


def test_a_repository_not_cloned_is_skipped(tmp_path: Path) -> None:
    result = _run_in(tmp_path, FakeRun(0, ""), _task("preflight"))
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.SKIPPED,
        RunReason(RunReasonKind.NOT_CLONED),
    )


OWN = ["mise", "exec", "--", "uv", "run", "--no-sync", "iglootools", "repo", "checks"]
LISTING = """\
  types                lint-types               Type-check the Python with ty
  fmt                  (group)                  fmt-ruff, fmt-dprint
"""


def _own(args: Sequence[str], *, check: str | None, status: int = 0) -> run.Launch:
    def listing(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        assert list(command) == [*OWN, args[0], "--list"]
        return subprocess.CompletedProcess(command, status, LISTING, "broken settings")

    return run.own_launch(args, run=listing, check=check)


def _locking_checkout(tmp_path: Path) -> Path:
    workspace = _checkout(tmp_path)
    lock = '[[package]]\nname = "iglootools"\n'
    (workspace / "nbkp" / "uv.lock").write_text(lock, encoding="utf-8")
    return workspace


def test_a_family_runs_through_the_iglootools_the_project_locks(tmp_path: Path) -> None:
    fake = FakeRun(0, "")
    launch = _own(["preflight", "--quick"], check=None)
    result = _run_in(_locking_checkout(tmp_path), fake, launch)
    assert result.outcome == RunOutcome.PASSED
    assert fake.commands == [[*OWN, "preflight", "--quick"]]


@pytest.mark.parametrize("check", ["types", "fmt"])
def test_a_check_or_group_the_project_has_is_run(tmp_path: Path, check: str) -> None:
    fake = FakeRun(0, "")
    _run_in(_locking_checkout(tmp_path), fake, _own(["lint", check], check=check))
    assert fake.commands == [[*OWN, "lint", check]]


def test_a_project_without_the_check_is_skipped(tmp_path: Path) -> None:
    fake = FakeRun(0, "")
    launch = _own(["lint", "eslint"], check="eslint")
    result = _run_in(_locking_checkout(tmp_path), fake, launch)
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.SKIPPED,
        RunReason(RunReasonKind.NO_SUCH_CHECK, subject="lint eslint"),
    )
    assert fake.commands == []


def test_a_project_whose_checks_cannot_be_listed_fails(tmp_path: Path) -> None:
    launch = _own(["lint", "types"], check="types", status=2)
    result = _run_in(_locking_checkout(tmp_path), FakeRun(0, ""), launch)
    assert (result.outcome, result.reason) == (
        RunOutcome.FAILED,
        RunReason(RunReasonKind.CHECKS_UNLISTED, error="broken settings"),
    )


def test_a_project_without_iglootools_is_skipped(tmp_path: Path) -> None:
    launch = _own(["lint"], check=None)
    result = _run_in(_checkout(tmp_path), FakeRun(0, ""), launch)
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.SKIPPED,
        RunReason(RunReasonKind.NO_IGLOOTOOLS),
    )


def test_clean_runs_through_the_iglootools_the_project_locks(tmp_path: Path) -> None:
    workspace = _locking_checkout(tmp_path)
    fake = FakeRun(0, "")
    result = _run_in(workspace, fake, run.clean_launch(["--dry-run"]))
    assert result.outcome == RunOutcome.PASSED
    assert fake.commands == [[*OWN[:-1], "project", "clean", "--dry-run"]]


def test_a_project_without_iglootools_is_not_cleaned(tmp_path: Path) -> None:
    fake = FakeRun(0, "")
    result = _run_in(_checkout(tmp_path), fake, run.clean_launch([]))
    assert result.reason == RunReason(RunReasonKind.NO_IGLOOTOOLS)
    assert fake.commands == []
