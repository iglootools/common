"""Run checks for a command: choose them, check their needs, report."""

import os
import shlex
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import typer

from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.invocation import invocation, tool_settings
from iglootools.preflight import requirements
from iglootools.preflight.output import format_status
from iglootools.projectfacts.owncommands import run_program
from iglootools.standards.checks import model, runner
from iglootools.standards.checks.cli.coverage import format_taken_name, project_context
from iglootools.standards.checks.model import Check, Family, Kind, check_command
from iglootools.standards.checks.registry import assemble, suites


def context(ctx: typer.Context) -> model.Context:
    """Return what decides the project's checks."""
    return project_context(invocation(ctx).root, tool_settings(ctx))


def available(ctx: typer.Context, runtime: str | None = None) -> list[Check]:
    """Return the project's checks, or exit on a bad one."""
    try:
        return assemble.available(replace(context(ctx), runtime=runtime))
    except suites.UnknownNeedError as error:
        warn(f"[tool.iglootools.test] {error}.")
        raise typer.Exit(1) from None
    except assemble.TakenNameError as error:
        warn(format_taken_name(error))
        raise typer.Exit(1) from None
    except suites.UnknownRuntimeError as error:
        known = ", ".join(error.known) or (
            "the project declares none under [tool.iglootools.test.runtimes]"
        )
        warn(f"No test runtime {error.name!r}: {known}.")
        raise typer.Exit(2) from None


def ensure_runtime_used(checks: Sequence[Check], runtime: str | None) -> None:
    """Exit with 2 if a *runtime* was asked for and none of *checks* runs on one."""
    if runtime is not None and not any(check.on_runtime for check in checks):
        warn(
            f"Nothing to run on {runtime}: none of these checks runs on a test"
            " runtime.",
        )
        raise typer.Exit(2)


def invoke(ctx: typer.Context, args: Sequence[str]) -> int:
    """
    Run another iglootools command in this process; return its exit status.

    The root command is the one *ctx* was started from: importing it here would be a
    cycle, since the root app imports every group.
    """
    root = invocation(ctx).root
    try:
        status = ctx.find_root().command.main(
            ["--root", str(root), *args],
            prog_name="iglootools",
            standalone_mode=False,
        )
    except typer.TyperException as error:
        warn(f"iglootools {' '.join(args)}: {error.format_message()}")
        return error.exit_code
    except typer.Abort:
        return 1
    return status if isinstance(status, int) else 0


def _format_command(check: Check, root: Path) -> str:
    match check.kind:
        case Kind.IGLOOTOOLS:
            return shlex.join(["iglootools", *check.argv])
        case _:
            return shlex.join(runner.command(check, root))


def _execute(ctx: typer.Context) -> runner.Execute:
    root = invocation(ctx).root
    environ = runner.guarded(runner.environment())

    def execute(check: Check) -> int:
        if check.kind == Kind.IGLOOTOOLS:
            return invoke(ctx, check.argv)
        return run_program(runner.command(check, root), root, environ)

    return execute


def _ready(root: Path, checks: Sequence[Check]) -> bool:
    """Check once what *checks* need; say how to fix what is missing."""
    results = requirements.check(runner.needed(checks), root, environ=os.environ)
    for result in results:
        if not result.ok:
            warn(
                f"Missing {result.requirement.name} ({format_status(result)}): it"
                f" {result.requirement.purpose}. Fix: {result.requirement.fix}.",
            )
    return all(result.ok for result in results)


def run_checks(
    ctx: typer.Context,
    checks: Sequence[Check],
    *,
    dry_run: bool,
    fail_fast: bool,
) -> None:
    """Check what *checks* need once, run each once, and report; exit 1 on a failure."""
    if runner.nested(os.environ):
        warn(
            "A check is already running: a command declared in"
            " [tool.iglootools.commands] runs an iglootools family command, which would"
            " run the checks again. Make it do its own work instead.",
        )
        raise typer.Exit(2)
    root = invocation(ctx).root
    if dry_run:
        needs = ", ".join(need.name for need in runner.needed(checks))
        say(f"[dry-run] Would check: {needs or 'nothing'}")
        for check in checks:
            say(f"[dry-run] Would run {check.task}: {_format_command(check, root)}")
        return
    if not checks:
        say("No check to run.")
        return
    if not _ready(root, checks):
        raise typer.Exit(1)

    def started(check: Check) -> None:
        say(f"▶ {check.task}: {_format_command(check, root)}")

    outcomes = runner.run_all(
        checks,
        _execute(ctx),
        on_start=started,
        fail_fast=fail_fast,
    )
    failed = [outcome for outcome in outcomes if not outcome.ok]
    say("")
    for outcome in failed:
        fix = (
            f" (fix with `{check_command(*outcome.check.fix)}`)"
            if outcome.check.fix is not None
            else ""
        )
        say(marked(Mark.FAILED, f"{outcome.check.task} failed{fix}"))
    skipped = len(checks) - len(outcomes)
    total = sum(outcome.seconds for outcome in outcomes)
    summary = f"{len(outcomes) - len(failed)} of {len(checks)} check(s) passed"
    summary += f", {skipped} not run" if skipped else ""
    summary += f", in {total:.0f}s."
    say(marked(Mark.FAILED if failed else Mark.OK, summary))
    if failed:
        raise typer.Exit(1)


def run_family(
    ctx: typer.Context,
    family: Family,
    names: list[str] | None,
    *,
    listing: bool,
    dry_run: bool,
    fail_fast: bool,
    quick: bool = False,
    runtime: str | None = None,
) -> None:
    """Run or list *family*'s checks, or those of *names*."""
    checks = available(ctx, runtime)
    if listing:
        members = [check for check in checks if check.family == family]
        for check in members:
            say(f"  {check.name:<20} {check.task:<24} {check.description}")
        for prefix, grouped in model.groups(checks, family).items():
            members_text = ", ".join(check.name for check in grouped)
            say(f"  {prefix:<20} {'(group)':<24} {members_text}")
        return
    try:
        selected = runner.select(checks, family, names or [], quick=quick)
    except runner.UnknownCheckError as error:
        warn(f"No {family} check or group {error.name!r}: {', '.join(error.known)}.")
        raise typer.Exit(2) from None
    ensure_runtime_used(selected, runtime)
    run_checks(ctx, selected, dry_run=dry_run, fail_fast=fail_fast)
