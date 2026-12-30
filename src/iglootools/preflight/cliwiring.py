"""Stop a command before its first change when it lacks a program or a credential."""

import os
from collections.abc import Sequence

import typer

from iglootools.cliwiring.console import warn
from iglootools.cliwiring.invocation import invocation
from iglootools.preflight import requirements
from iglootools.preflight.output import format_status


def ensure(ctx: typer.Context, needed: Sequence[requirements.Requirement]) -> None:
    """
    Exit 1, saying how to fix each, unless every one of *needed* is met.

    Called by a subsystem's commands before their first change, so a missing tool stops
    them before any branch, pull request or tag exists.
    """
    missing = [
        result
        for result in requirements.check(
            needed,
            invocation(ctx).root,
            environ=os.environ,
        )
        if not result.ok
    ]
    for result in missing:
        warn(
            f"Missing {result.requirement.name} ({format_status(result)}): it "
            f"{result.requirement.purpose}. Fix: {result.requirement.fix}.",
        )
    if missing:
        warn("Run `iglootools preflight` to check everything.")
        raise typer.Exit(1)
