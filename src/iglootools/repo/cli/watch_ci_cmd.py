"""The `iglootools repo watch-ci` command."""

import time
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.github.cliwiring.session import REPO_OPTION, github_session
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.pullrequests import output, verdict, watch
from iglootools.repo.cli.app import app
from iglootools.repo.cli.pullrequest import (
    PULL_ARGUMENT,
    TIMEOUT_OPTION,
    pushed_head,
)


@app.command("watch-ci", epilog=rules_epilog(rules.WATCH_THE_CHECKS))
def watch_ci_cmd(
    ctx: typer.Context,
    pr: Annotated[int, PULL_ARGUMENT],
    repo: Annotated[str | None, REPO_OPTION] = None,
    timeout: Annotated[int, TIMEOUT_OPTION] = 1800,
    *,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Wait for a pull request's checks, and say which failed. Never merges.

    Waits as merge-when-green does: for the checks a ruleset requires that have not
    started yet, and, from a clone, for GitHub to report the commit last pushed from
    it. Stops at the first failure, without waiting for the other checks, and prints the
    command that shows the log of each failed job. Judges the checks alone, so a draft
    or a missing review does not matter. Exits 1 when a check fails, when a conflict
    keeps the checks from starting, or at the timeout.
    """
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    where = f"{repository.slug}#{pr}"
    try:
        if dry_run:
            _preview(github, repository, pr)
            return
        look = watch.wait_for_verdict(
            github,
            repository,
            pr,
            checks_only=True,
            sleep=time.sleep,
            now=time.monotonic,
            report=lambda event: say(f"{where}: {output.format_event(event)}"),
            timeout=timeout,
            expected_head=pushed_head(ctx, github, repository, pr),
        )
    except GitHubError as error:
        warn(marked(Mark.FAILED, f"{where}: {error.detail}"))
        raise typer.Exit(1) from error
    said = f"{where}: {output.format_watch_outcome(look)}."
    if look.verdict.action is verdict.Action.DONE:
        say(marked(Mark.OK, said))
        return
    warn(marked(Mark.FAILED, said))
    _print_log_hints(look, repository)
    raise typer.Exit(1)


def _preview(github: GitHub, repository: Repository, pr: int) -> None:
    """Say what one look at the checks finds; exit 1 when one has failed already."""
    look = watch.look_at_checks(github, repository, pr)
    would = "Would wait" if look.verdict.action is verdict.Action.WAIT else "Would stop"
    said = output.format_verdict(look.verdict)
    say(f"[dry-run] {repository.slug}#{pr}: {would}: {said}.")
    if look.verdict.action is verdict.Action.REFUSE:
        _print_log_hints(look, repository)
        raise typer.Exit(1)


def _print_log_hints(look: watch.Look, repository: Repository) -> None:
    for line in output.format_log_hints(look.failed, repository):
        warn(line)
