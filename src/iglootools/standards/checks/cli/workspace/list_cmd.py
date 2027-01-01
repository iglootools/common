"""The `iglootools workspace checks list` command."""

import json
from typing import Annotated

import typer

from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    warn,
)
from iglootools.projectfacts.errors import ProjectError
from iglootools.projectfacts.settings import load_settings
from iglootools.repo import clone
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.standards.checks.cli import coverage as coverage_cli
from iglootools.standards.checks.coverage import Coverage, ToolConfigError
from iglootools.standards.checks.output import coverage_json, format_coverage
from iglootools.standards.checks.registry import assemble, suites
from iglootools.workspace import repositories
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session


def list_cmd(
    ctx: typer.Context,
    *,
    files: Annotated[bool, coverage_cli.FILES_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
) -> None:
    """
    List every project's checks, with the tracked files each one reads.

    `repo checks list` in every checkout the workspace has, as this release of
    iglootools declares the checks. A repository that is not cloned, or has no
    mise.toml, so is no project, is skipped. Fails if a project's settings or tool
    configuration cannot be read.
    """
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh, announce=warn)
    found: dict[str, Coverage] = {}
    failed = False
    for repository in session.repositories:
        path = repositories.checkout_path(session.workspace, repository)
        if not clone.is_checkout(path) or not (path / "mise.toml").is_file():
            warn(marked(Mark.SKIPPED, f"{repository.name}: no project here"))
            continue
        try:
            found[repository.name] = coverage_cli.coverage_of(
                path,
                load_settings(path),
            )
        except ProjectError:
            failed = True
            warn(
                marked(
                    Mark.FAILED,
                    f"{repository.name}: [tool.iglootools] cannot be read; run"
                    f" 'iglootools --root {path} repo checks' for why",
                ),
            )
        except (
            suites.UnknownNeedError,
            assemble.TakenNameError,
            ToolConfigError,
        ) as error:
            failed = True
            warn(
                marked(
                    Mark.FAILED,
                    f"{repository.name}: {coverage_cli.format_coverage_error(error)}",
                ),
            )
    match output:
        case OutputFormat.JSON:
            data = {name: coverage_json(coverage) for name, coverage in found.items()}
            emit(json.dumps({"projects": data}, indent=2), file)
        case OutputFormat.HUMAN:
            emit(
                "\n".join(
                    line
                    for name, coverage in found.items()
                    for line in [
                        name,
                        *(
                            f"  {line}"
                            for line in format_coverage(coverage, files=files)
                        ),
                    ]
                ),
                file,
            )
    if failed:
        raise typer.Exit(1)
