"""The `iglootools repo checks list` command."""

import json
from typing import Annotated

import typer

from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    emit,
    warn,
)
from iglootools.cliwiring.invocation import invocation, tool_settings
from iglootools.standards.checks import coverage
from iglootools.standards.checks.cli.coverage import (
    FILES_OPTION,
    coverage_of,
    format_coverage_error,
)
from iglootools.standards.checks.output import coverage_json, format_coverage
from iglootools.standards.checks.registry import assemble, suites


def list_cmd(
    ctx: typer.Context,
    *,
    files: Annotated[bool, FILES_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List every check of the project, with the tracked files each one reads.

    By family: each check's name, full name, fix and description, the guideline
    sections it enforces, then the globs it reads and how many tracked files they
    match. A check with no fixed set of files,
    such as a test suite, says so. Then the tracked files no check reads, by type.
    --files names the files; JSON always does.
    """
    try:
        found = coverage_of(invocation(ctx).root, tool_settings(ctx))
    except (
        suites.UnknownNeedError,
        assemble.TakenNameError,
        coverage.ToolConfigError,
    ) as error:
        warn(format_coverage_error(error))
        raise typer.Exit(1) from None
    match output:
        case OutputFormat.JSON:
            emit(json.dumps(coverage_json(found), indent=2), file)
        case OutputFormat.HUMAN:
            emit("\n".join(format_coverage(found, files=files)), file)
