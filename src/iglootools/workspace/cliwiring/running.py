"""Running one command in every project of the workspace, and saying how it went."""

import os
import tempfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import typer
from rich.text import Text

from iglootools.cliwiring.console import Mark, marked, progress, say, tally, warn
from iglootools.foundation import parallel, process
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.workspace import output, run
from iglootools.workspace.cliwiring.session import Session, start_session


def run_everywhere(
    ctx: typer.Context,
    command: str,
    launch: run.Launch,
    *,
    cache_ttl: str,
    refresh: bool,
    jobs: int,
    dry_run: bool,
    show_output: bool = False,
) -> None:
    """
    Run what *launch* returns in every project, calling it *command* in messages.

    *show_output* prints what it said in each project, not only where it failed.
    """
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
            _print_run(result, show_output=show_output)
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


def _print_run(result: run.ProjectRun, *, show_output: bool) -> None:
    """Print how the command ended in one project; a failure, with its log's end."""
    match result.outcome:
        case run.RunOutcome.PASSED:
            say(marked(Mark.OK, f"{result.name}: passed in {result.seconds:.0f}s"))
            if show_output and result.log is not None:
                for line in result.log.read_text(encoding="utf-8").splitlines():
                    say(f"  | {line}")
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
