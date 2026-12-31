"""The `iglootools workspace pull-requests renovate-dry-run` command."""

import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    progress,
    say,
    warn,
)
from iglootools.foundation import parallel
from iglootools.foundation.kebab import kebab
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.pullrequests.dependencies import output as dependencies_output
from iglootools.pullrequests.dependencies.everywhere import (
    LookupSkipReason,
    ProjectLookup,
    look_up_in,
)
from iglootools.pullrequests.dependencies.lookup import LookupResult, RenovateError
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session


def renovate_dry_run_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List the updates Renovate would propose in every project, writing nothing.

    `repo pull-requests renovate-dry-run` in every checkout the workspace has, at once,
    each with the Renovate its mise.toml pins. It reads the working trees, so a change
    to a renovate.json shows its effect before it is pushed; a preset a project extends
    is read from GitHub, at the release the project pins. A repository that is not
    cloned, or has no renovate.json, is skipped. LOG_LEVEL=debug shows what Renovate
    does. Fails if Renovate does in any project, or rejects its configuration.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    session = start_session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Looking updates up with Renovate",
        [r.name for r in session.repositories],
    ) as done:
        found = parallel.each(
            session.repositories,
            lambda repository: look_up_in(session.workspace, repository),
            on_done=lambda repository, _: done(repository.name),
        )
    _print_logs(found)
    match output:
        case OutputFormat.JSON:
            emit(json.dumps([_lookup_json(each) for each in found], indent=2), file)
        case OutputFormat.HUMAN:
            _print_lookups(found, file)
    if any(isinstance(each.outcome, RenovateError) for each in found):
        raise typer.Exit(1)


def _print_logs(found: Sequence[ProjectLookup]) -> None:
    """Print what Renovate logged in each project, apart from the result."""
    for each in found:
        match each.outcome:
            case LookupResult(log=log) | RenovateError(log=log) if log.strip():
                warn(f"{each.name}:")
                for line in log.rstrip("\n").splitlines():
                    warn(f"  | {line}")
            case _:
                pass


def _print_lookups(found: Sequence[ProjectLookup], file: Path | None) -> None:
    text = Text("\n").join([line for each in found for line in _lookup_lines(each)])
    if file is None:
        say(text)
    else:
        emit(text.plain, file)


def _lookup_lines(found: ProjectLookup) -> list[Text]:
    """Return a line saying how the lookup ended in a project, then its updates."""
    match found.outcome:
        case LookupSkipReason() as reason:
            said = dependencies_output.format_skip(reason)
            return [marked(Mark.SKIPPED, f"{found.name}: skipped, {said}")]
        case RenovateError(kind=kind):
            said = dependencies_output.format_failure(kind)
            return [marked(Mark.FAILED, f"{found.name}: {said}")]
        case LookupResult(updates=()):
            return [marked(Mark.OK, f"{found.name}: no updates")]
        case LookupResult(updates=updates):
            lines = dependencies_output.format_proposed(updates).splitlines()
            return [
                marked(Mark.OK, f"{found.name}:"),
                *(Text(f"  {line}") for line in lines),
            ]


def _lookup_json(found: ProjectLookup) -> dict[str, object]:
    """Return a project's lookup as the JSON output names its fields."""
    outcome = found.outcome
    return {
        "repository": found.name,
        "updates": [dataclasses.asdict(update) for update in outcome.updates]
        if isinstance(outcome, LookupResult)
        else None,
        "skipped": kebab(outcome) if isinstance(outcome, LookupSkipReason) else None,
        "failure": kebab(outcome.kind) if isinstance(outcome, RenovateError) else None,
    }
