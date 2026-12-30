"""
The `iglootools repo` commands that run the checks.

lint, fmt, gen, lock, test and preflight, plus `mise-tasks`, which generates their
mise aliases, and `checks`, which lists them all with the files each reads.
"""

import json
import os
import shlex
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Annotated

import typer

from iglootools.build import tasks
from iglootools.build.owncommands import run_program
from iglootools.checks import coverage, misetasks, model, runner
from iglootools.checks.cliwiring import (
    FILES_OPTION,
    coverage_of,
    format_coverage_error,
    format_taken_name,
    project_context,
)
from iglootools.checks.model import Check, Family, Kind, check_command
from iglootools.checks.output import coverage_json, format_coverage
from iglootools.checks.registry import assemble, suites
from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    say,
    warn,
)
from iglootools.cliwiring.invocation import invocation, tool_settings
from iglootools.preflight import requirements
from iglootools.preflight.output import format_status

NAMES_ARGUMENT = typer.Argument(
    help="Checks to run, by name or group (`fmt` runs fmt-ruff and fmt-dprint);"
    " every one of the family without any. --list names them.",
    show_default=False,
)
LIST_OPTION = typer.Option("--list", help="List the family's checks, and stop.")
DRY_RUN_OPTION = typer.Option(
    "--dry-run",
    "-n",
    help="Say what would run, and what it needs, and stop.",
)
FAIL_FAST_OPTION = typer.Option(
    "--fail-fast",
    help="Stop at the first failure, rather than run every check and report.",
)
QUICK_OPTION = typer.Option("--quick", help="Run only the quick tests.")
TEST_RUNTIME_OPTION = typer.Option(
    suites.RUNTIME_OPTION,
    help="Run the suites that need a test runtime on this one, of those"
    " pyproject.toml declares; on its default without.",
    show_default=False,
)


def _context(ctx: typer.Context) -> model.Context:
    return project_context(invocation(ctx).root, tool_settings(ctx))


def _available(ctx: typer.Context, runtime: str | None = None) -> list[Check]:
    try:
        return assemble.available(replace(_context(ctx), runtime=runtime))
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


def _ensure_runtime_used(checks: Sequence[Check], runtime: str | None) -> None:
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


def _family(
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
    checks = _available(ctx, runtime)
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
    _ensure_runtime_used(selected, runtime)
    run_checks(ctx, selected, dry_run=dry_run, fail_fast=fail_fast)


def lint(
    ctx: typer.Context,
    names: Annotated[list[str] | None, NAMES_ARGUMENT] = None,
    *,
    listing: Annotated[bool, LIST_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    fail_fast: Annotated[bool, FAIL_FAST_OPTION] = False,
) -> None:
    """
    Run the project's lints, every one or those named, each once.

    Which apply follows from the project's files and tool.iglootools; the project's
    own commands under tool.iglootools.commands.lint run after. What they need is
    checked once first; every lint runs, and the failures are listed at the end.
    """
    _family(
        ctx,
        Family.LINT,
        names,
        listing=listing,
        dry_run=dry_run,
        fail_fast=fail_fast,
    )


def fmt(
    ctx: typer.Context,
    names: Annotated[list[str] | None, NAMES_ARGUMENT] = None,
    *,
    listing: Annotated[bool, LIST_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    fail_fast: Annotated[bool, FAIL_FAST_OPTION] = False,
) -> None:
    """Format the project's files with each formatter that applies, or those named."""
    _family(
        ctx,
        Family.FMT,
        names,
        listing=listing,
        dry_run=dry_run,
        fail_fast=fail_fast,
    )


def gen(
    ctx: typer.Context,
    names: Annotated[list[str] | None, NAMES_ARGUMENT] = None,
    *,
    listing: Annotated[bool, LIST_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    fail_fast: Annotated[bool, FAIL_FAST_OPTION] = False,
) -> None:
    """
    Regenerate what the project generates: mise tasks, references, tables of contents.

    Each generator has a lint of the same name that fails when its output is stale.
    """
    _family(
        ctx,
        Family.GEN,
        names,
        listing=listing,
        dry_run=dry_run,
        fail_fast=fail_fast,
    )


def lock(
    ctx: typer.Context,
    names: Annotated[list[str] | None, NAMES_ARGUMENT] = None,
    *,
    listing: Annotated[bool, LIST_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    fail_fast: Annotated[bool, FAIL_FAST_OPTION] = False,
) -> None:
    """
    Regenerate every lock file the project has, mise.lock first, or those named.

    mise.lock goes first, so a uv or Python bump is locked before uv.lock is. Locking
    needs only git and mise: it is how a stale environment is fixed.
    """
    _family(
        ctx,
        Family.LOCK,
        names,
        listing=listing,
        dry_run=dry_run,
        fail_fast=fail_fast,
    )


def run_tests(
    ctx: typer.Context,
    names: Annotated[list[str] | None, NAMES_ARGUMENT] = None,
    *,
    quick: Annotated[bool, QUICK_OPTION] = False,
    test_runtime: Annotated[str | None, TEST_RUNTIME_OPTION] = None,
    listing: Annotated[bool, LIST_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    fail_fast: Annotated[bool, FAIL_FAST_OPTION] = False,
) -> None:
    """
    Run the project's tests: every suite of tool.iglootools.test.suites, or some.

    A suite's `needs`, such as docker, is checked once with the rest, before any runs.
    """
    _family(
        ctx,
        Family.TEST,
        names,
        listing=listing,
        dry_run=dry_run,
        fail_fast=fail_fast,
        quick=quick,
        runtime=test_runtime,
    )


def preflight(
    ctx: typer.Context,
    *,
    quick: Annotated[
        bool,
        typer.Option(
            "--quick",
            help="Run the quick tests only, and not the project's preflight commands.",
        ),
    ] = False,
    fix: Annotated[
        bool,
        typer.Option(
            "--fix",
            help="Format first, so formatting alone never fails the run.",
        ),
    ] = False,
    test_runtime: Annotated[str | None, TEST_RUNTIME_OPTION] = None,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    fail_fast: Annotated[bool, FAIL_FAST_OPTION] = False,
) -> None:
    """
    Run every lint and test, what CI runs, each check once; --quick before a commit.

    The project's own commands under tool.iglootools.commands.preflight run last, in the
    full run only. With --fix, the formatters run first, and the files they rewrote are
    listed.
    """
    checks = _available(ctx, test_runtime)
    chosen = runner.preflight(checks, quick=quick)
    _ensure_runtime_used(chosen, test_runtime)
    if fix and not dry_run:
        root = invocation(ctx).root
        before = tasks.snapshot(root)
        run_checks(
            ctx,
            runner.select(checks, Family.FMT),
            dry_run=False,
            fail_fast=True,
        )
        after = tasks.snapshot(root)
        if before is not None and after is not None:
            for path in tasks.reformatted(before, after):
                warn(f"Reformatted {os.path.relpath(path, root)}; commit it.")
    run_checks(
        ctx,
        chosen,
        dry_run=dry_run,
        fail_fast=fail_fast,
    )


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
        *misetasks.aliases(_available(ctx)),
        *misetasks.reports(_context(ctx)),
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
                " `iglootools repo mise-tasks`.",
            )
            raise typer.Exit(1)
        say(f"The {len(generated)} iglootools tasks in mise.toml are up to date.")
        return
    if updated != current:
        path.write_text(updated, encoding="utf-8")
        say(f"Updated the {len(generated)} iglootools tasks in mise.toml.")
    else:
        say(f"The {len(generated)} iglootools tasks in mise.toml are up to date.")


def checks_cmd(
    ctx: typer.Context,
    *,
    files: Annotated[bool, FILES_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List every check of the project, with the tracked files each one reads.

    By family: each check's name, mise task, fix and description, the guideline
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
