"""The `iglootools workspace run` command, and the family commands built on it."""

import os
import shlex
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools import parallel, process, rules
from iglootools.build import cliwiring as build_wiring, tasks
from iglootools.cliwiring.console import Mark, marked, progress, say, tally, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, tool_runner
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
    _run_everywhere(
        ctx,
        shlex.join(tasks.mise_command(task, ctx.args)),
        run.task_launch(task, ctx.args),
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


def _run_everywhere(
    ctx: typer.Context,
    command: str,
    launch: run.Launch,
    *,
    cache_ttl: str,
    refresh: bool,
    jobs: int,
    dry_run: bool,
) -> None:
    """Run what *launch* returns in every project, calling it *command* in messages."""
    ensure(ctx, requirements.WORKSPACE_MISE)
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    if dry_run:
        _preview_run(session, command, launch)
        return
    log_dir = Path(tempfile.mkdtemp(prefix="iglootools-run-"))
    runner = process.logged(process.child_environment(os.environ))
    say(f"Running {command} in each project")
    with progress(
        f"Running {command}",
        [r.name for r in session.repositories],
    ) as done:

        def finished(
            repository: OrganizationRepository,
            result: run.ProjectRun,
        ) -> None:
            _print_run(result)
            done(repository.name)

        results = parallel.each(
            session.repositories,
            lambda repository: run.run_in(
                session.workspace,
                repository,
                launch,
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
    Run `iglootools repo preflight` in every project: every lint and test CI runs.

    Each project runs it through the iglootools it locks; arguments after the options
    go to it. Run it before review of a change made in several projects at once.
    """
    _run_own(
        ctx,
        ["preflight", *ctx.args],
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
    Run `iglootools repo preflight --quick` in every project: lints and fast tests.

    `iglootools workspace preflight -- --quick`, with the same options. Run it before
    each commit of a change made in several projects.
    """
    _run_own(
        ctx,
        ["preflight", "--quick", *ctx.args],
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


def _run_own(
    ctx: typer.Context,
    args: Sequence[str],
    *,
    check: str | None = None,
    cache_ttl: str,
    refresh: bool,
    jobs: int,
    dry_run: bool,
) -> None:
    """Run `iglootools repo` with *args* in every project, through the one it locks."""
    _run_everywhere(
        ctx,
        shlex.join(["iglootools", "repo", *args]),
        run.own_launch(args, run=tool_runner(), check=check),
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


CHECK_ARGUMENT = typer.Argument(
    help="One check or group of the family, as `repo lint --list` names it (`types`);"
    " every one without.",
    show_default=False,
)


FAMILIES = {
    "lint": "Run every project's lints, or one check or group of them.",
    "fmt": "Format every project's files, or with one formatter.",
    "gen": "Regenerate what every project generates, or one generator.",
    "lock": "Regenerate every project's lock files, or one of them.",
    "test": "Run every project's tests, or one suite.",
}
"""Each family of checks every project can run, and what its command does."""


def build_family_command(family: str) -> Callable[..., None]:
    """Return the command that runs *family*, or one check of it, in every project."""

    def command(
        ctx: typer.Context,
        check: Annotated[str | None, CHECK_ARGUMENT] = None,
        *,
        cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
        refresh: Annotated[bool, REFRESH_OPTION] = False,
        jobs: Annotated[int, JOBS_OPTION] = 0,
        dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    ) -> None:
        _run_own(
            ctx,
            [family, *([check] if check is not None else []), *ctx.args],
            check=check,
            cache_ttl=cache_ttl,
            refresh=refresh,
            jobs=jobs,
            dry_run=dry_run,
        )

    return command


def format_family_help(family: str) -> str:
    """Return the help of the command that runs *family* in every project."""
    return (
        f"{FAMILIES[family]}\n\nRuns `iglootools repo {family}`, or only the check"
        " named, in each project, through the iglootools it locks, so each project runs"
        " the checks of the release it pins. A project without the check, or without"
        " iglootools, is skipped."
    )


for each_family in FAMILIES:
    app.command(
        each_family,
        context_settings=build_wiring.EXTRA_ARGS,
        epilog=rules_epilog(rules.RUN_THE_CHECKS),
        help=format_family_help(each_family),
    )(build_family_command(each_family))


def _preview_run(session: Session, command: str, launch: run.Launch) -> None:
    for repository in session.repositories:
        match run.command_in(session.workspace, repository, launch):
            case run.RunReason() as reason:
                said = output.format_run_reason(reason)
                failed = reason.outcome == run.RunOutcome.FAILED
                line = f"[dry-run] {repository.name}: {said}"
                if failed:
                    warn(line)
                else:
                    say(f"{line}, skipped")
            case _:
                say(f"[dry-run] {repository.name}: would run {command}")


def _print_run(result: run.ProjectRun) -> None:
    """Print how the command ended in one project; a failure, with its log's end."""
    match result.outcome:
        case run.RunOutcome.PASSED:
            say(marked(Mark.OK, f"{result.name}: passed in {result.seconds:.0f}s"))
        case run.RunOutcome.SKIPPED:
            say(marked(Mark.SKIPPED, f"{result.name}: skipped, {_reason(result)}"))
        case run.RunOutcome.FAILED:
            warn(marked(Mark.FAILED, f"{result.name}: failed, {_reason(result)}"))
            for line in result.tail:
                warn(f"  | {line}")


def _reason(result: run.ProjectRun) -> str:
    return output.format_run_reason(result.reason) if result.reason else ""


def _print_run_summary(results: Sequence[run.ProjectRun], log_dir: Path) -> bool:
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
