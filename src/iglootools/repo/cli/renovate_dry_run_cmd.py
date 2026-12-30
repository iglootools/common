"""The `iglootools repo renovate-dry-run` command."""

import dataclasses
import json
import os

import typer

from iglootools import rules
from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    spinning,
    warn,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.dependencies import lookup, output as dependencies_output
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.repo.cli.app import app


@app.command("renovate-dry-run", epilog=rules_epilog(rules.VALIDATE_RENOVATE))
def renovate_dry_run_cmd(
    ctx: typer.Context,
    *,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List the updates Renovate would propose, from this checkout, writing nothing.

    Runs the Renovate mise.toml pins on the working tree, so a change to
    renovate.json shows its effect before it is pushed. Each line is an update:
    Renovate's manager, the file, the dependency, its version and the ones proposed.
    Needs a GitHub token: GITHUB_COM_TOKEN, or the one gh uses. LOG_LEVEL=debug
    shows what Renovate does. Fails if Renovate does, or rejects the configuration.
    """
    ensure(
        ctx,
        (requirements.RENOVATE,)
        if os.environ.get(lookup.TOKEN_VARIABLE, "")
        else (requirements.RENOVATE, requirements.GITHUB_TOKEN),
    )
    try:
        with spinning("Looking updates up with Renovate"):
            found = lookup.look_up(invocation(ctx).root)
    except lookup.RenovateError as error:
        _print_log(error.log)
        warn(marked(Mark.FAILED, dependencies_output.format_failure(error.kind)))
        raise typer.Exit(1) from None
    _print_log(found.log)
    match output:
        case OutputFormat.JSON:
            emit(
                json.dumps([dataclasses.asdict(u) for u in found.updates], indent=2),
                file,
            )
        case OutputFormat.HUMAN:
            emit(dependencies_output.format_proposed(found.updates), file)


def _print_log(log: str) -> None:
    if log.strip():
        warn(log.rstrip("\n"))
