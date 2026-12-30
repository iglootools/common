"""The `iglootools workspace run` command, and the family commands built on it."""

import os
import shlex
import tempfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools import parallel, process, rules
from iglootools.build import cliwiring as build_wiring, tasks
from iglootools.checkout import clone
from iglootools.cliwiring.console import Mark, marked, progress, say, tally, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
    OrganizationRepository,
)
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.workspace import output, run
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cli.session import Session, start_session

JOBS_OPTION = typer.Option(
    "--jobs",
    "-j",
    min=0,
    help="How many projects run at once; 0, the default, runs them all.",
)


@app.command(
    "run",
    context_settings=build_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS),
)
def run_cmd(
    ctx: typer.Context,
    task: Annotated[str, typer.Argument(help="The mise task to run in each project.")],
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run one mise task in every project of the workspace, and say where it passed.

    Arguments after the task go to it, as `iglootools repo run` passes them. Each
    project's output goes to a log file, named at the end; a failure shows the end of
    its log. A repository that is not cloned, or has no such task, is skipped. The task
    runs in the project's own environment, not common's. Fails if it failed anywhere.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    if dry_run:
        _preview_run(session, task, ctx.args)
        return
    log_dir = Path(tempfile.mkdtemp(prefix="iglootools-run-"))
    runner = process.logged(process.child_environment(os.environ))
    command = shlex.join(tasks.mise_command(task, ctx.args))
    say(f"Running {command} in each project")
    with progress(
        f"Running {command}",
        [r.name for r in session.repositories],
    ) as done:

        def finished(repository: OrganizationRepository, result: run.TaskRun) -> None:
            _print_run(result)
            done(repository.name)

        results = parallel.each(
            session.repositories,
            lambda repository: run.run_in(
                session.workspace,
                repository,
                task,
                ctx.args,
                log_dir,
                run=runner,
            ),
            jobs=jobs or None,
            on_done=finished,
        )
    if not _print_run_summary(results, log_dir):
        raise typer.Exit(1)


@app.command(
    "preflight",
    context_settings=build_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.PREFLIGHT_BEFORE_REVIEW),
)
def preflight_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run every project's preflight task: every lint and test, what CI runs.

    `iglootools workspace run preflight`, with the same options; arguments after them
    go to the task. Run it before review of a change made in several projects at once.
    """
    run_cmd(
        ctx,
        "preflight",
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


@app.command(
    "preflight-quick",
    context_settings=build_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.CHECK_EACH_COMMIT),
)
def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run every project's preflight-quick task: every lint and the fast tests.

    `iglootools workspace run preflight-quick`, with the same options; arguments after
    them go to the task. Run it before each commit of a change made in several projects.
    """
    run_cmd(
        ctx,
        "preflight-quick",
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


CHECK_ARGUMENT = typer.Argument(
    help="One check or group of the family, run as its mise task (`lint types` runs"
    " lint-types); every one without.",
    show_default=False,
)


def _family_task(family: str, check: str | None) -> str:
    """Return the mise task running *check* of *family*: generators go unprefixed."""
    if check is None:
        return family
    return check if family == "gen" else f"{family}-{check}"


def _family_command(family: str, summary: str) -> None:
    def command(
        ctx: typer.Context,
        check: Annotated[str | None, CHECK_ARGUMENT] = None,
        *,
        cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
        refresh: Annotated[bool, REFRESH_OPTION] = False,
        jobs: Annotated[int, JOBS_OPTION] = 0,
        dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    ) -> None:
        run_cmd(
            ctx,
            _family_task(family, check),
            cache_ttl=cache_ttl,
            refresh=refresh,
            jobs=jobs,
            dry_run=dry_run,
        )

    app.command(
        family,
        context_settings=build_wiring.EXTRA_ARGS,
        epilog=rules_epilog(rules.RUN_THE_CHECKS),
        help=(
            f"{summary}\n\n`iglootools workspace run {family}`, or the task of the"
            " check named, in each project, through its own iglootools, so each"
            " project runs the checks of the release it pins. A project without the"
            " task is skipped."
        ),
    )(command)


_family_command("lint", "Run every project's lints, or one check or group of them.")

_family_command("fmt", "Format every project's files, or with one formatter.")

_family_command("gen", "Regenerate what every project generates, or one generator.")

_family_command("lock", "Regenerate every project's lock files, or one of them.")

_family_command("test", "Run every project's tests, or one suite.")


def _preview_run(session: Session, task: str, args: Sequence[str]) -> None:
    command = shlex.join(tasks.mise_command(task, args))
    for repository in session.repositories:
        path = clone.checkout_path(session.workspace, repository)
        if not clone.is_checkout(path):
            say(f"[dry-run] {repository.name}: not cloned, skipped")
            continue
        try:
            has_task = task in {found.name for found in tasks.list_tasks(path)}
        except tasks.TaskListError as error:
            warn(f"[dry-run] {repository.name}: mise: {error}")
            continue
        say(
            f"[dry-run] {repository.name}: would run {command}"
            if has_task
            else f"[dry-run] {repository.name}: has no task {task!r}, skipped",
        )


def _print_run(result: run.TaskRun) -> None:
    """Print how the task ended in one project, with the end of its log if it failed."""
    match result.outcome:
        case run.RunOutcome.PASSED:
            say(marked(Mark.OK, f"{result.name}: passed in {result.seconds:.0f}s"))
        case run.RunOutcome.SKIPPED:
            say(marked(Mark.SKIPPED, f"{result.name}: skipped, {_reason(result)}"))
        case run.RunOutcome.FAILED:
            warn(marked(Mark.FAILED, f"{result.name}: failed, {_reason(result)}"))
            for line in result.tail:
                warn(f"  | {line}")


def _reason(result: run.TaskRun) -> str:
    return output.format_run_reason(result.reason) if result.reason else ""


def _print_run_summary(results: Sequence[run.TaskRun], log_dir: Path) -> bool:
    """Print the count of each outcome and the logs' directory; tell if none failed."""
    counts = Counter(result.outcome for result in results)
    summary = tally(
        [
            (counts[run.RunOutcome.PASSED], "passed", Mark.OK),
            (counts[run.RunOutcome.FAILED], "failed", Mark.FAILED),
            (counts[run.RunOutcome.SKIPPED], "skipped", Mark.SKIPPED),
        ],
    )
    say(Text.assemble(summary, f". Logs: {log_dir}"))
    return not counts[run.RunOutcome.FAILED]
