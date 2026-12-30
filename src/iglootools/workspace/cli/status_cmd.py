"""The `iglootools workspace status` command, and printing the status table."""

import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from iglootools import parallel, rules
from iglootools.checkout import clone, output as checkout_output, status
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    progress,
    rules_epilog,
    say,
    styled,
    warn,
)
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
)
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import (
    CACHE_TTL_OPTION,
    FETCH_OPTION,
    REFRESH_OPTION,
)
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
            emit(json.dumps([_status_json(row) for row in found], indent=2), file)
        case OutputFormat.HUMAN:
            print_status(found, file)
    if any(row.problem for row in found):
        raise typer.Exit(1)


def _status_json(row: status.RepositoryStatus) -> dict[str, object]:
    """Return a status row as JSON, its problem worded, or "" when there is none."""
    return {
        **{
            field.name: getattr(row, field.name)
            for field in dataclasses.fields(row)
            if field.name != "problem"
        },
        "problem": checkout_output.format_status_problem(row.problem)
        if row.problem
        else "",
    }


def print_status(found: Sequence[status.RepositoryStatus], file: Path | None) -> None:
    """Print a row per repository, to *file* or the terminal; warn of each problem."""
    table = Table()
    for header in ("repository", "branch"):
        table.add_column(header, no_wrap=True)
    for header in ("changes", "vs origin", "branches", "worktrees", "PRs"):
        table.add_column(header)
    for row in found:
        table.add_row(*_status_cells(row))
    if file is None:
        Console(highlight=False).print(table)
    else:
        with file.open("w", encoding="utf-8") as handle:
            Console(file=handle, highlight=False, width=200).print(table)
    for row in found:
        if row.problem:
            problem = checkout_output.format_status_problem(row.problem)
            warn(marked(Mark.FAILED, f"{row.name}: {problem}"))


def _status_mark(row: status.RepositoryStatus) -> Mark:
    """
    Return how a repository stands at a glance.

    Failed when its status could not be read, skipped when not cloned, a warning when
    its checkout differs from origin's default branch: changes, commits ahead or
    behind, or a detached HEAD.
    """
    match row:
        case status.RepositoryStatus(problem=problem) if problem:
            return Mark.FAILED
        case status.RepositoryStatus(cloned=False):
            return Mark.SKIPPED
        case _ if row.changes or row.ahead or row.behind or not row.branch:
            return Mark.WARNING
        case _:
            return Mark.OK


def _status_cells(row: status.RepositoryStatus) -> list[Text]:
    """Return a status row's cells, as Text: names are not markup."""
    pulls = Text(
        f"{row.open_pulls}"
        + (f" ({row.renovate_pulls} Renovate)" if row.renovate_pulls else ""),
    )
    name = marked(_status_mark(row), row.name)
    if not row.cloned:
        empty = [Text()] * 4
        return [name, styled("not cloned", Mark.SKIPPED), *empty, pulls]
    standing = (
        styled("up to date", Mark.OK)
        if not row.ahead and not row.behind
        else styled(
            ", ".join(
                [
                    *([f"{row.ahead} ahead"] if row.ahead else []),
                    *([f"{row.behind} behind"] if row.behind else []),
                ],
            ),
            Mark.WARNING,
        )
    )
    return [
        name,
        Text(row.branch) if row.branch else styled("detached", Mark.WARNING),
        styled(str(row.changes), Mark.WARNING) if row.changes else Text(),
        standing,
        Text(str(len(row.branches)) if row.branches else ""),
        Text(str(row.worktrees) if row.worktrees else ""),
        pulls,
    ]
