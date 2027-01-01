"""The `iglootools workspace project run` command."""

import shlex
from typing import Annotated

import typer

from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.project import launch
from iglootools.projectfacts import tasks
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cliwiring.options import (
    CACHE_TTL_OPTION,
    JOBS_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cliwiring.running import run_everywhere


def run_cmd(
    ctx: typer.Context,
    task: Annotated[str, typer.Argument(help="The mise task to run in each project.")],
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run one mise task in every project of the workspace, and say where it passed.

    Arguments after the task go to it, as `iglootools repo project run` passes them.
    Each project's output goes to a log file, named at the end; a failure shows the end
    of its log. A repository that is not cloned, or has no such task, is skipped. The
    task runs in the project's own environment, not common's. Fails if it failed
    anywhere.
    """
    run_everywhere(
        ctx,
        shlex.join(tasks.mise_command(task, ctx.args)),
        launch.task_launch(task, ctx.args),
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )
