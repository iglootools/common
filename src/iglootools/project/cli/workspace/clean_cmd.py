"""The `iglootools workspace project clean` command."""

import shlex
from typing import Annotated

import typer

from iglootools.project import launch
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cliwiring.options import (
    CACHE_TTL_OPTION,
    JOBS_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cliwiring.running import run_everywhere


def clean_cmd(
    ctx: typer.Context,
    *,
    computer: Annotated[
        bool,
        typer.Option(
            "--computer",
            help="Also clean each project's other worktrees, and what it left on this"
            " computer, which can be slow to get back.",
        ),
    ] = False,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            "-n",
            help="Say what would be deleted in each project, change nothing.",
        ),
    ] = False,
) -> None:
    """
    Delete what development leaves behind in every project of the workspace.

    Runs `iglootools repo project clean` in each project, through the iglootools it
    locks, and prints what it deleted. All of it comes back by itself, and files git
    tracks stay. Nothing asks first: --dry-run lists what would go. A repository that
    is not cloned, or does not lock iglootools, is skipped.
    """
    options = [
        *(["--computer"] if computer else []),
        *(["--dry-run"] if dry_run else []),
    ]
    run_everywhere(
        ctx,
        shlex.join(["iglootools", "repo", "project", "clean", *options]),
        launch.clean_launch(options),
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        # The dry run is each project's own: only it knows what it would delete.
        dry_run=False,
        show_output=True,
    )
