"""The `iglootools repo checks mise-tasks` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.invocation import invocation
from iglootools.standards.checks import misetasks
from iglootools.standards.cli.running import available, context


def mise_tasks(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Fail if mise.toml's generated tasks are out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Generate the mise tasks that run the checks, between markers in mise.toml.

    One task per check, group and family, and renovate-dry-run where there is a
    renovate.json, each running the iglootools command, so the tasks are the same in
    every project that has them and follow each release. A project may do without: the
    block is added at the end of a mise.toml that lacks it, and kept up to date from
    then on. The hand-written tasks it replaces are removed.
    """
    root = invocation(ctx).root
    path = root / "mise.toml"
    if not path.is_file():
        warn(f"No mise.toml at {root}.")
        raise typer.Exit(2)
    generated = [
        *misetasks.aliases(available(ctx)),
        *misetasks.reports(context(ctx)),
    ]
    current = path.read_text(encoding="utf-8")
    updated = misetasks.splice(
        current,
        misetasks.render(generated),
        [alias.name for alias in generated],
    )
    if check:
        if updated != current:
            warn(
                "mise.toml's iglootools tasks are out of date. Run"
                " `iglootools repo checks mise-tasks`.",
            )
            raise typer.Exit(1)
        say(f"The {len(generated)} iglootools tasks in mise.toml are up to date.")
        return
    if updated != current:
        path.write_text(updated, encoding="utf-8")
        say(f"Updated the {len(generated)} iglootools tasks in mise.toml.")
    else:
        say(f"The {len(generated)} iglootools tasks in mise.toml are up to date.")
