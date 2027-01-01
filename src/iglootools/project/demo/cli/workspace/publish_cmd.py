"""The `iglootools workspace demo publish` command."""

import shlex
from typing import Annotated

import typer

from iglootools.project import launch
from iglootools.project.demo.cli import publishing
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cliwiring.options import (
    CACHE_TTL_OPTION,
    JOBS_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cliwiring.running import run_everywhere


def publish_cmd(
    ctx: typer.Context,
    *,
    no_merge: Annotated[bool, publishing.NO_MERGE_OPTION] = False,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, publishing.DRY_RUN_OPTION] = False,
) -> None:
    """
    Publish the demo of every project's latest release, where it is not yet.

    Runs `iglootools repo demo publish` in each project, through the iglootools it
    locks, and prints what it did. A repository that is not cloned, does not lock
    iglootools, or records no demo, is skipped.
    """
    options = [
        *(["--no-merge"] if no_merge else []),
        *(["--dry-run"] if dry_run else []),
    ]
    run_everywhere(
        ctx,
        shlex.join(["iglootools", "repo", "demo", "publish", *options]),
        launch.publish_demo_launch(options),
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        # The dry run is each project's own: only it knows what is left to publish.
        dry_run=False,
        show_output=True,
    )
