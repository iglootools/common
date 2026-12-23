"""The `iglootools repo status` command."""

import dataclasses
import json
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    emit,
    rules_epilog,
    spinning,
)
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository
from iglootools.workspace import status
from iglootools.workspace.cli import (
    options as workspace_options,
    status_cmd as workspace_status,
)


@app.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))
def status_cmd(
    ctx: typer.Context,
    *,
    fetch: Annotated[bool, workspace_options.FETCH_OPTION] = True,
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
    match output:
        case OutputFormat.JSON:
            emit(json.dumps(dataclasses.asdict(found), indent=2), file)
        case OutputFormat.HUMAN:
            workspace_status.print_status([found], file)
    if found.problem:
        raise typer.Exit(1)
