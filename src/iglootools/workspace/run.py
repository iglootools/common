"""
Run one mise task in every checkout of the workspace, and say where it passed.

Each task's output goes to a log file of its own rather than the terminal, where
several running at once would interleave; a failure shows the end of its log. A
repository that is not cloned, or whose project has no such task, is skipped.

The task runs in its project's environment, not in the one `iglootools` itself runs
in: that one is common's, and its virtual environment's `bin`, first on PATH, would
otherwise put common's Python and tools ahead of the project's own.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path

from iglootools.build import tasks
from iglootools.github.repositories import OrganizationRepository
from iglootools.process import RunLogged
from iglootools.workspace import clone

TAIL_LINES = 20


class RunOutcome(StrEnum):
    """How a task ended in one repository."""

    PASSED = auto()
    FAILED = auto()
    SKIPPED = auto()


class RunReasonKind(StrEnum):
    """Why a task was skipped, or failed, in one repository."""

    NOT_CLONED = auto()
    NO_SUCH_TASK = auto()
    TASKS_UNLISTED = auto()
    EXITED = auto()


@dataclass(frozen=True)
class RunReason:
    """
    Why a task was skipped or failed, with the fields its kind uses.

    *task* is the task the project lacks; *error* why mise could not list its tasks;
    *exit_status* what the task exited with.
    """

    kind: RunReasonKind
    task: str = ""
    error: tasks.TaskListError | None = None
    exit_status: int = 0


@dataclass(frozen=True)
class TaskRun:
    """
    How a task ended in one repository.

    *reason* says why it was skipped or failed; *log* is where its output went, and
    *tail* the end of it for a failure.
    """

    name: str
    outcome: RunOutcome
    reason: RunReason | None = None
    seconds: float = 0.0
    log: Path | None = None
    tail: list[str] = field(default_factory=list[str])


def run_in(
    workspace: Path,
    repository: OrganizationRepository,
    task: str,
    args: Sequence[str],
    log_dir: Path,
    *,
    run: RunLogged,
    list_tasks: Callable[[Path], list[tasks.Task]] = tasks.list_tasks,
    now: Callable[[], float] = time.monotonic,
) -> TaskRun:
    """
    Run *task* with *args* through mise in *repository*'s checkout, if it has the task.

    Its output goes to `<log_dir>/<repository>.log`. Never raises for the task or
    mise: a failure is the outcome of the result.
    """
    path = clone.checkout_path(workspace, repository)
    if not clone.is_checkout(path):
        return TaskRun(
            repository.name,
            RunOutcome.SKIPPED,
            RunReason(RunReasonKind.NOT_CLONED),
        )
    try:
        names = {found.name for found in list_tasks(path)}
    except tasks.TaskListError as error:
        return TaskRun(
            repository.name,
            RunOutcome.FAILED,
            RunReason(RunReasonKind.TASKS_UNLISTED, error=error),
        )
    if task not in names:
        return TaskRun(
            repository.name,
            RunOutcome.SKIPPED,
            RunReason(RunReasonKind.NO_SUCH_TASK, task=task),
        )
    log = log_dir / f"{repository.name}.log"
    started = now()
    status = run(tasks.mise_command(task, args), path, log)
    seconds = now() - started
    if status == 0:
        return TaskRun(repository.name, RunOutcome.PASSED, seconds=seconds, log=log)
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return TaskRun(
        repository.name,
        RunOutcome.FAILED,
        RunReason(RunReasonKind.EXITED, exit_status=status),
        seconds=seconds,
        log=log,
        tail=lines[-TAIL_LINES:],
    )
