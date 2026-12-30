"""The `iglootools preflight` command: check every program and credential needed."""

import os
from typing import Annotated

import typer

from iglootools.cliwiring.console import say
from iglootools.cliwiring.invocation import invocation
from iglootools.preflight import requirements
from iglootools.preflight.output import format_status


def preflight(
    ctx: typer.Context,
    *,
    tasks: Annotated[
        bool,
        typer.Option(
            "--tasks",
            help="Check only what the project's mise tasks need, and print only what "
            "is missing.",
        ),
    ] = False,
) -> None:
    """
    Check that every program and credential the iglootools commands use is there.

    Each subsystem checks its own before its first change; this checks them all at once,
    with what each is for, which commands need it, and how to fix what is missing. With
    --tasks, checks what the project's mise tasks need (git, mise, the tools mise.toml
    pins and the dependencies mise deps installs), and says nothing when all is there:
    the lint-toolchain task every lint, formatter and test depends on runs it.
    """
    results = requirements.check(
        requirements.TASKS if tasks else requirements.ALL,
        invocation(ctx).root,
        environ=os.environ,
    )
    for result in results:
        if tasks and result.ok:
            continue
        mark = "✓" if result.ok else "✗"
        needed = ", ".join(requirements.needed_by(result.requirement))
        say(
            f"{mark} {result.requirement.name:<13} {format_status(result)}"
            f" — {result.requirement.purpose} (iglootools {needed})",
        )
        if not result.ok:
            say(f"  Fix: {result.requirement.fix}")
    if not all(result.ok for result in results):
        raise typer.Exit(1)
