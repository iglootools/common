"""What `workspace project` runs in each project: a mise task, or its own command."""

from collections.abc import Callable, Sequence
from pathlib import Path

from iglootools.projectfacts import locks, tasks
from iglootools.projectfacts.errors import ProjectError
from iglootools.projectfacts.metadata import load_project
from iglootools.projectfacts.owncommands import project_iglootools
from iglootools.workspace.run import Launch, RunReason, RunReasonKind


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


def clean_launch(options: Sequence[str]) -> Launch:
    """Return what cleans a project with *options*, by the iglootools it locks."""

    def launch(path: Path) -> tuple[str, ...] | RunReason:
        if not locks.locks_iglootools(path):
            return RunReason(RunReasonKind.NO_IGLOOTOOLS)
        return project_iglootools("repo", "project", "clean", *options)

    return launch


def publish_demo_launch(options: Sequence[str]) -> Launch:
    """Return what publishes a project's demo with *options*, if it records one."""

    def launch(path: Path) -> tuple[str, ...] | RunReason:
        if not locks.locks_iglootools(path):
            return RunReason(RunReasonKind.NO_IGLOOTOOLS)
        try:
            records_demo = load_project(path).demo.script.exists()
        except ProjectError:
            # The project's own run fails on the same settings, and says what is wrong.
            records_demo = True
        if not records_demo:
            return RunReason(RunReasonKind.NO_DEMO)
        return project_iglootools("repo", "demo", "publish", *options)

    return launch
