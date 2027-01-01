from collections.abc import Sequence
from pathlib import Path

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


def _task(_path: Path) -> tuple[str, ...]:
    return ("mise", "run", "preflight", "--verbose")


def _nothing(_path: Path) -> RunReason:
    return RunReason(RunReasonKind.NO_SUCH_TASK, subject="preflight")


def test_a_passing_command_is_timed_and_logged(tmp_path: Path) -> None:
    workspace = _checkout(tmp_path)
    fake = FakeRun(0, "ok\n")
    result = _run_in(workspace, fake, _task)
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
    result = _run_in(workspace, FakeRun(1, output), _task)
    assert (result.outcome, result.reason) == (
        RunOutcome.FAILED,
        RunReason(RunReasonKind.EXITED, exit_status=1),
    )
    assert result.tail == [f"line {n}" for n in range(10, 30)]


def test_a_project_with_nothing_to_run_is_skipped(tmp_path: Path) -> None:
    fake = FakeRun(0, "")
    result = _run_in(_checkout(tmp_path), fake, _nothing)
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.SKIPPED,
        RunReason(RunReasonKind.NO_SUCH_TASK, subject="preflight"),
    )
    assert fake.commands == []


def test_a_repository_not_cloned_is_skipped(tmp_path: Path) -> None:
    result = _run_in(tmp_path, FakeRun(0, ""), _task)
    assert result == ProjectRun(
        "nbkp",
        RunOutcome.SKIPPED,
        RunReason(RunReasonKind.NOT_CLONED),
    )
