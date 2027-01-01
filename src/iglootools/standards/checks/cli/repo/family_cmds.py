"""The commands that run a family of checks, and preflight, which runs several."""

import os
from typing import Annotated

import typer

from iglootools.cliwiring.console import (
    warn,
)
from iglootools.cliwiring.invocation import invocation
from iglootools.projectfacts import tasks
from iglootools.standards.checks import runner
from iglootools.standards.checks.cli.running import (
    available,
    ensure_runtime_used,
    run_checks,
    run_family,
)
from iglootools.standards.checks.model import Family
from iglootools.standards.checks.registry import suites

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
    run_family(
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
    run_family(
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
    Regenerate what the project generates: workflows, references, tables of contents.

    Each generator has a lint of the same name that fails when its output is stale.
    """
    run_family(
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
    run_family(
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
    run_family(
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
    checks = available(ctx, test_runtime)
    chosen = runner.preflight(checks, quick=quick)
    ensure_runtime_used(chosen, test_runtime)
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
