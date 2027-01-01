"""The `iglootools repo pull-requests renovate` command."""

import threading
from typing import Annotated

import typer

from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    spinning,
)
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.pullrequests.cli import renovating as dependencies_wiring
from iglootools.repo.cliwiring import this_repository
from iglootools.services.github.cliwiring.session import rate_limit_pause


def renovate_cmd(
    ctx: typer.Context,
    *,
    merge_them: Annotated[bool, dependencies_wiring.MERGE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List this repository's open Renovate and Dependabot pull requests, and merge them.

    As `workspace pull-requests renovate` does for every repository: each comes with the
    dependencies it updates and what merge-when-green would do next, and --merge
    merges every one it would not refuse, once its checks pass, one after the other.
    When GitHub's rate limit is used up, --merge says so and waits for it to reset.
    Fails if one could not be read, or was not merged.
    """
    stop = threading.Event()
    pause = rate_limit_pause(stop)
    github, repository, _ = this_repository(
        ctx,
        pause=pause if merge_them and not dry_run else None,
    )
    with spinning(
        f"Reading the Renovate and Dependabot pull requests of {repository.name}",
    ):
        pulls, problem = dependencies_wiring.renovate_pulls(github, repository)
    if not dependencies_wiring.finish_renovate(
        github,
        pulls,
        [problem] if problem else [],
        merge_them=merge_them,
        dry_run=dry_run,
        output=output,
        file=file,
        stop=stop,
        pause=pause,
    ):
        raise typer.Exit(1)
