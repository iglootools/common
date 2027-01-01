"""The `iglootools workspace pull-requests renovate` command."""

import threading
from typing import Annotated

import typer

from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    progress,
    say,
    warn,
)
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.pullrequests.cli.renovating import (
    MERGE_OPTION,
    every_renovate_pull,
    finish_renovate,
)
from iglootools.services.github.cliwiring.session import rate_limit_pause
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session


def renovate_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    merge_them: Annotated[bool, MERGE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List the open Renovate and Dependabot pull requests, and merge them.

    Across the organization: Renovate's routine updates and Dependabot's security
    updates. Each comes with the dependencies it updates, as its description lists
    them (the first few; JSON gives them all), and what merge-when-green would do
    next: merge, wait for its checks, or refuse, and why. With --merge, merges every
    one it would not refuse, once its checks pass, deleting its branch: the
    repositories at once, the pull requests of one repository one after the other.
    When GitHub's rate limit is used up, --merge says so and waits for it to reset.
    Fails if one could not be read, or was not merged.
    """
    stop = threading.Event()
    pause = rate_limit_pause(stop)
    session = start_session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
        pause=pause if merge_them and not dry_run else None,
    )
    with progress(
        "Reading the Renovate and Dependabot pull requests",
        [r.name for r in session.repositories],
    ) as done:
        pulls, problems = every_renovate_pull(
            session.github,
            session.repositories,
            stop=stop,
            on_done=done,
        )
    if not finish_renovate(
        session.github,
        pulls,
        problems,
        merge_them=merge_them,
        dry_run=dry_run,
        output=output,
        file=file,
        stop=stop,
        pause=pause,
    ):
        raise typer.Exit(1)
