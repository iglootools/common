"""The `iglootools repo renovate` command."""

import json
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    rules_epilog,
    spinning,
    warn,
)
from iglootools.dependencies import cli as dependencies_cli
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository
from iglootools.workspace.cli import (
    options as workspace_options,
)


@app.command(
    "renovate",
    epilog=rules_epilog(rules.DEPENDENCY_AUTOMATION, rules.WORK_ACROSS_PROJECTS),
)
def renovate_cmd(
    ctx: typer.Context,
    *,
    merge_them: Annotated[bool, dependencies_cli.MERGE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List this repository's open Renovate and Dependabot pull requests, and merge them.

    As workspace renovate does for every repository: each comes with the
    dependencies it updates and what merge-when-green would do next, and --merge
    merges every one it would not refuse, once its checks pass, one after the other.
    Fails if one could not be read, or was not merged.
    """
    github, repository, _ = this_repository(ctx)
    with spinning(
        f"Reading the Renovate and Dependabot pull requests of {repository.name}",
    ):
        pulls, problem = dependencies_cli.renovate_pulls(github, repository)
    match output:
        case OutputFormat.JSON:
            emit(
                json.dumps([dependencies_cli.pull_json(p) for p in pulls], indent=2),
                file,
            )
        case OutputFormat.HUMAN:
            dependencies_cli.print_pulls(pulls, file)
    for line in [
        problem,
        *(f"#{p.number}: {p.error.detail}" for p in pulls if p.error),
    ]:
        if line:
            warn(marked(Mark.FAILED, line))
    merged = (
        dependencies_cli.merge_pulls(github, pulls, dry_run=dry_run)
        if merge_them
        else True
    )
    if problem or any(p.error for p in pulls) or not merged:
        raise typer.Exit(1)
