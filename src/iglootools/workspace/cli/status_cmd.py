"""The `iglootools workspace status` command, and printing the status table."""

import json
from typing import Annotated

import typer

from iglootools import parallel, rules
from iglootools.checkout import clone, status
from iglootools.checkout.cli.options import FETCH_OPTION
from iglootools.checkout.cli.statustable import print_status, status_json
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    emit,
    progress,
    rules_epilog,
    say,
    warn,
)
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
)
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cli.session import start_session


@app.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))
def status_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    fetch: Annotated[bool, FETCH_OPTION] = True,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Show where every repository stands, changing nothing but fetched refs.

    For each: the branch its checkout is on, its uncommitted changes, its default
    branch's commits ahead of and behind origin's, its other local branches and
    worktrees, and its open pull requests, Renovate's among them. Clones nothing: a
    repository the workspace lacks shows as not cloned. Fails if a status could not
    be read.
    """
    session = start_session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Reading the status",
        [r.name for r in session.repositories],
    ) as done:
        found = parallel.each(
            session.repositories,
            lambda repository: status.read_status(
                clone.checkout_path(session.workspace, repository),
                repository,
                session.github,
                fetch=fetch,
            ),
            on_done=lambda repository, _: done(repository.name),
        )
    match output:
        case OutputFormat.JSON:
            emit(json.dumps([status_json(row) for row in found], indent=2), file)
        case OutputFormat.HUMAN:
            print_status(found, file)
    if any(row.problem for row in found):
        raise typer.Exit(1)
