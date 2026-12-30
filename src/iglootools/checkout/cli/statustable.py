"""Print where checkouts stand: the status table, and each row as JSON."""

import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

from iglootools.checkout import output as checkout_output, status
from iglootools.cliwiring import (
    Mark,
    OutputFormat,
    emit,
    marked,
    styled,
    warn,
)


def status_json(row: status.RepositoryStatus) -> dict[str, object]:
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


def show_status(
    found: status.RepositoryStatus | Sequence[status.RepositoryStatus],
    output: OutputFormat,
    file: Path | None,
) -> None:
    """Print *found* as *output* says; as JSON, one repository is one object."""
    rows = [found] if isinstance(found, status.RepositoryStatus) else found
    match output:
        case OutputFormat.JSON:
            data = [status_json(row) for row in rows]
            emit(json.dumps(data if rows is found else data[0], indent=2), file)
        case OutputFormat.HUMAN:
            print_status(rows, file)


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
