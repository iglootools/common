"""
Run one command in every checkout of the workspace, and say where it passed.

It is a family of the project's checks, run by the iglootools the project locks, or a
mise task a person names. Each command's output goes to a log file of its own rather
than the terminal, where several running at once would interleave; a failure shows the
end of its log. A repository that is not cloned, or whose project has no such check or
task, is skipped.

The command runs in its project's environment, not in the one `iglootools` itself runs
in: that one is common's, and its virtual environment's `bin`, first on PATH, would
otherwise put common's Python and tools ahead of the project's own.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import Run, RunLogged
from iglootools.projectfacts import locks, tasks
from iglootools.projectfacts.owncommands import project_iglootools
from iglootools.repo import clone
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.workspace import repositories

TAIL_LINES = 20


class RunOutcome(StrEnum):
    """How a command ended in one repository."""

    PASSED = auto()
    FAILED = auto()
    SKIPPED = auto()


class RunReasonKind(StrEnum):
    """Why a command was skipped, or failed, in one repository."""

    NOT_CLONED = auto()
    NO_IGLOOTOOLS = auto()
    NO_SUCH_TASK = auto()
    NO_SUCH_CHECK = auto()
    TASKS_UNLISTED = auto()
    CHECKS_UNLISTED = auto()
    EXITED = auto()


_FAILURES = frozenset(
    {
        RunReasonKind.TASKS_UNLISTED,
        RunReasonKind.CHECKS_UNLISTED,
        RunReasonKind.EXITED,
    },
)
"""The reasons that are a failure; for any other, the command had nothing to run."""


@dataclass(frozen=True)
class RunReason:
    """
    Why a command was skipped or failed, with the fields its kind uses.

    *subject* is the task or the check the project lacks (`lint types`); *error* why
    they could not be listed; *exit_status* what the command exited with.
    """

    kind: RunReasonKind
    subject: str = ""
    error: str = ""
    exit_status: int = 0

    @property
    def outcome(self) -> RunOutcome:
        """Return how a run ends for this reason."""
        return RunOutcome.FAILED if self.kind in _FAILURES else RunOutcome.SKIPPED


@dataclass(frozen=True)
class ProjectRun:
    """
    How a command ended in one repository.

    *reason* says why it was skipped or failed; *log* is where its output went, and
    *tail* the end of it for a failure.
    """

    name: str
    outcome: RunOutcome
    reason: RunReason | None = None
    seconds: float = 0.0
    log: Path | None = None
    tail: list[str] = field(default_factory=list[str])


type Launch = Callable[[Path], tuple[str, ...] | RunReason]
"""Returns what to run in the checkout at a path, or why there is nothing to run."""


def task_launch(
    task: str,
    args: Sequence[str],
    *,
    list_tasks: Callable[[Path], list[tasks.Task]] = tasks.list_tasks,
) -> Launch:
    """Return what runs the mise *task* with *args* in a project that has it."""

    def launch(path: Path) -> tuple[str, ...] | RunReason:
        try:
            names = {found.name for found in list_tasks(path)}
        except tasks.TaskListError as error:
            return RunReason(RunReasonKind.TASKS_UNLISTED, error=str(error))
        if task not in names:
            return RunReason(RunReasonKind.NO_SUCH_TASK, subject=task)
        return tuple(tasks.mise_command(task, args))

    return launch


def own_launch(args: Sequence[str], *, run: Run, check: str | None = None) -> Launch:
    """
    Return what runs `iglootools repo checks` with *args*, the one each project locks.

    With *check*, a check or group that must be the second of *args*, after its family:
    a project without it has nothing to run. It is asked of the project's iglootools,
    since a check may be new in a later release, or be the project's own.
    """

    def launch(path: Path) -> tuple[str, ...] | RunReason:
        if not locks.locks_iglootools(path):
            return RunReason(RunReasonKind.NO_IGLOOTOOLS)
        if check is not None:
            family = args[0]
            listed = run(project_iglootools("repo", "checks", family, "--list"), path)
            if listed.returncode != 0:
                said = listed.stderr.strip() or listed.stdout.strip()
                return RunReason(RunReasonKind.CHECKS_UNLISTED, error=said)
            if check not in _first_words(listed.stdout):
                return RunReason(
                    RunReasonKind.NO_SUCH_CHECK,
                    subject=f"{family} {check}",
                )
        return project_iglootools("repo", "checks", *args)

    return launch


def clean_launch(options: Sequence[str]) -> Launch:
    """Return what cleans a project with *options*, by the iglootools it locks."""

    def launch(path: Path) -> tuple[str, ...] | RunReason:
        if not locks.locks_iglootools(path):
            return RunReason(RunReasonKind.NO_IGLOOTOOLS)
        return project_iglootools("repo", "project", "clean", *options)

    return launch


def _first_words(listing: str) -> set[str]:
    """Return the first word of each indented line of a `--list`: a check or group."""
    return {
        line.split()[0]
        for line in listing.splitlines()
        if line.startswith("  ") and line.strip()
    }


def run_in(
    workspace: Path,
    repository: OrganizationRepository,
    launch: Launch,
    log_dir: Path,
    *,
    run: RunLogged,
    now: Callable[[], float] = time.monotonic,
) -> ProjectRun:
    """
    Run what *launch* returns for *repository*'s checkout, if it has anything to run.

    Its output goes to `<log_dir>/<repository>.log`. Never raises for the command: a
    failure is the outcome of the result.
    """
    command = command_in(workspace, repository, launch)
    if isinstance(command, RunReason):
        return ProjectRun(repository.name, command.outcome, command)
    log = log_dir / f"{repository.name}.log"
    started = now()
    status = run(command, repositories.checkout_path(workspace, repository), log)
    seconds = now() - started
    if status == 0:
        return ProjectRun(repository.name, RunOutcome.PASSED, seconds=seconds, log=log)
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return ProjectRun(
        repository.name,
        RunOutcome.FAILED,
        RunReason(RunReasonKind.EXITED, exit_status=status),
        seconds=seconds,
        log=log,
        tail=lines[-TAIL_LINES:],
    )


def command_in(
    workspace: Path,
    repository: OrganizationRepository,
    launch: Launch,
) -> tuple[str, ...] | RunReason:
    """Return what *launch* would run in *repository*'s checkout, or why nothing."""
    path = repositories.checkout_path(workspace, repository)
    if not clone.is_checkout(path):
        return RunReason(RunReasonKind.NOT_CLONED)
    return launch(path)
