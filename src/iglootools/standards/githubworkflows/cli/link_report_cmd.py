"""The `iglootools repo github-workflows link-report` command."""

import os
from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, relative_path
from iglootools.foundation import rules
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.services.github.cliwiring.session import github_session
from iglootools.standards.githubworkflows import linkreport
from iglootools.standards.githubworkflows.actions import (
    AnnotationLevel,
)
from iglootools.standards.githubworkflows.cli.annotations import annotate
from iglootools.standards.githubworkflows.cli.app import app


def _run_url(environ: dict[str, str]) -> str:
    """Return the run's page, from the variables every Actions run sets, or empty."""
    parts = [environ.get(name, "") for name in _RUN_VARIABLES]
    return "{}/{}/actions/runs/{}".format(*parts) if all(parts) else ""


_RUN_VARIABLES = ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")


def _read_report(path: Path, root: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        warn(f"{relative_path(path, root)} exists but cannot be read: {error}")
        raise typer.Exit(1) from None


@app.command("link-report", epilog=rules_epilog(rules.LINK_CHECKER))
def link_report_cmd(
    ctx: typer.Context,
    *,
    report: Annotated[
        Path,
        typer.Option(help="lychee's Markdown report."),
    ] = Path("lychee/out.md"),
    title: Annotated[
        str,
        typer.Option(help="Title of the issue that reports broken links."),
    ] = "Link Checker Report",
    labels: Annotated[
        str,
        typer.Option(help="Comma-separated labels for that issue."),
    ] = "report, automated issue",
    repo: Annotated[
        str | None,
        typer.Option(
            "--repo",
            envvar="GITHUB_REPOSITORY",
            help="owner/name of the repository; default: $GITHUB_REPOSITORY, "
            "else the origin remote.",
        ),
    ] = None,
    run_url: Annotated[
        str | None,
        typer.Option(help="The run to link to; default: the current Actions run."),
    ] = None,
) -> None:
    """
    Keep one issue reporting broken links, from a lychee report.

    Files the issue when links are broken, or updates the open one, and closes it once
    none are. Fails, showing the report, when lychee did not complete a run, rather than
    filing an empty issue. Run by the shared link checker, reusable-check-links.yml.
    """
    root = invocation(ctx).root
    path = report if report.is_absolute() else root / report
    text = _read_report(path, root)
    outcome = linkreport.classify_report(text)
    if outcome == linkreport.LinkCheckOutcome.NOT_RAN:
        annotate(
            AnnotationLevel.ERROR,
            f"lychee did not complete a run: {relative_path(path, root)} has no "
            "summary. Check the arguments in reusable-check-links.yml.",
        )
        say(text if text is not None else "(no report)")
        raise typer.Exit(1)
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    url = run_url if run_url is not None else _run_url(dict(os.environ))
    issue = linkreport.ReportIssue(
        repository,
        title,
        [label.strip() for label in labels.split(",") if label.strip()],
    )
    try:
        _act_on_report(
            github,
            issue,
            outcome,
            linkreport.fit_body(text or "", url),
            url,
        )
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None


def _act_on_report(
    github: GitHub,
    issue: linkreport.ReportIssue,
    outcome: linkreport.LinkCheckOutcome,
    body: str,
    run_url: str,
) -> None:
    open_report = linkreport.find_open_report(github, issue)
    action = linkreport.plan_report(
        broken=outcome == linkreport.LinkCheckOutcome.BROKEN,
        open_report=open_report,
    )
    slug = issue.repository.slug
    match (action, open_report):
        case (linkreport.ReportAction.CREATE, _):
            number = linkreport.file_report(github, issue, body)
            say(f"Broken links: filed {slug}#{number}.")
        case (linkreport.ReportAction.UPDATE, int() as number):
            linkreport.update_report(github, issue, number, body)
            say(f"Broken links: updated {slug}#{number}.")
        case (linkreport.ReportAction.CLOSE, int() as number):
            linkreport.close_report(github, issue, number, run_url)
            say(f"No broken links: closed {slug}#{number}.")
        case _:
            say("No broken links, and no open report.")
