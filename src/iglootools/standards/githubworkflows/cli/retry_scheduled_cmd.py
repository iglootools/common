"""The `iglootools repo github-workflows retry-scheduled` command."""

from datetime import UTC, datetime
from typing import Annotated

import typer
from rich.text import Text

from iglootools.cliwiring.console import Mark, marked, say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import tool_settings
from iglootools.foundation import rules
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.services.github.cliwiring.session import github_session
from iglootools.standards.githubworkflows import retries
from iglootools.standards.githubworkflows.cli.app import app


@app.command("retry-scheduled", epilog=rules_epilog(rules.RETRY_SCHEDULED))
def retry_scheduled_cmd(
    ctx: typer.Context,
    *,
    repo: Annotated[
        str | None,
        typer.Option(
            "--repo",
            envvar="GITHUB_REPOSITORY",
            help="owner/name of the repository; default: $GITHUB_REPOSITORY, "
            "else the origin remote.",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            "-n",
            help="Say which runs would be retried, and retry none.",
        ),
    ] = False,
) -> None:
    """
    Run failed scheduled runs again, for the type of failure the project names.

    For each tool.iglootools.workflows.retry table, looks at the workflow's last
    scheduled run, and starts its failed jobs again when the table covers the failure:
    GitHub had no runner free (no-runner), or any failure (failed). Gives up after the
    table's days and max-retries. A retry runs the commit the run was started on. Run
    every few hours by the shared retry workflow,
    reusable-retry-scheduled-workflows.yml.
    """
    policies = tool_settings(ctx).retries
    if not policies:
        say("No workflow has a tool.iglootools.workflows.retry policy.")
        return
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    outcomes = retries.retry_scheduled(
        github,
        repository,
        policies,
        now=datetime.now(UTC),
        dry_run=dry_run,
    )
    for outcome in outcomes:
        say(format_retry(outcome, dry_run=dry_run))
    if any(outcome.error is not None for outcome in outcomes):
        raise typer.Exit(1)


def format_retry(outcome: retries.Outcome, *, dry_run: bool) -> Text:
    """Return the line saying what was done about one workflow's last scheduled run."""
    name = outcome.policy.workflow
    url = "" if outcome.run is None else f": {outcome.run.url}"
    if outcome.error is not None:
        return marked(Mark.FAILED, f"{name}: {outcome.error.detail}")
    match outcome.decision:
        case retries.Decision.RETRY:
            does = "[dry-run] Would retry" if dry_run else "Retried"
            return marked(Mark.OK, f"{name}: {does} the last scheduled run{url}")
        case retries.Decision.NOT_FAILED:
            return marked(Mark.OK, f"{name}: the last scheduled run did not fail")
        case retries.Decision.NO_RUN | None:
            return marked(Mark.SKIPPED, f"{name}: no scheduled run yet")
        case retries.Decision.NOT_OVER:
            return marked(Mark.SKIPPED, f"{name}: the run is not over{url}")
        case retries.Decision.HAD_RUNNER:
            return marked(
                Mark.WARNING,
                f"{name}: left alone, it failed, but not for lack of a runner{url}",
            )
        case retries.Decision.TOO_OLD:
            days = outcome.policy.days
            return marked(
                Mark.WARNING,
                f"{name}: gave up, the run is more than {days} days old{url}",
            )
        case retries.Decision.OUT_OF_RETRIES:
            most = outcome.policy.max_retries
            return marked(Mark.WARNING, f"{name}: gave up after {most} retries{url}")
