"""The `iglootools repo status` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.checkout import status
from iglootools.checkout.cliwiring import options, statustable
from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    spinning,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository


@app.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))
def status_cmd(
    ctx: typer.Context,
    *,
    fetch: Annotated[bool, options.FETCH_OPTION] = True,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Show where this repository stands, as workspace status does for every one.

    The branch the checkout is on, its uncommitted changes, its default branch's
    commits ahead of and behind origin's, its other local branches and worktrees, and
    its open pull requests, Renovate's among them. Changes nothing but fetched refs.
    Fails if the status could not be read.
    """
    github, repository, root = this_repository(ctx)
    with spinning(f"Reading the status of {repository.name}"):
        found = status.read_status(root, repository, github, fetch=fetch)
    statustable.show_status(found, output, file)
    if found.problem:
        raise typer.Exit(1)
