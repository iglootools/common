"""The `iglootools repo ship` command."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, invocation
from iglootools.git import output
from iglootools.git.local import GitStepError
from iglootools.github.client import GitHubError, Repository
from iglootools.github.cliwiring.session import github_session
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.pullrequests import output as pullrequests_output, pulls, ship
from iglootools.repo.cli.app import app
from iglootools.repo.cli.merge_when_green_cmd import tidy_checkout


@app.command(
    "ship",
    epilog=rules_epilog(rules.MERGE_WHEN_GREEN, rules.REBASE_BEFORE_REVIEW),
)
def ship_cmd(
    ctx: typer.Context,
    *,
    branch: Annotated[
        str | None,
        typer.Option(
            "--branch",
            help="Name of the branch for commits made on the default branch; default:"
            " after the commit's subject. On a branch of any other name, give that"
            " branch, to confirm that all its commits ship.",
        ),
    ] = None,
    title: Annotated[
        str | None,
        typer.Option(
            "--title",
            help="Title of the pull request; default: the commit's subject. Needed for"
            " several commits.",
        ),
    ] = None,
    no_merge: Annotated[
        bool,
        typer.Option("--no-merge", help="Open the pull request, do not merge it."),
    ] = False,
    timeout: Annotated[
        int,
        typer.Option(help="Give up on the checks after this many seconds.", min=1),
    ] = 1800,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Ship the commits checked out: branch, rebase, open a pull request, merge once green.

    For a mechanical change, such as a version bump, whose commit says all there is to
    say. Commits made on the default branch move to a new branch named after the commit
    (`chore(x): install y 2.6` goes to chore/x/install-y-2.6), and the local default
    branch goes back to origin's; commits on another branch stay there, and need
    --branch to confirm it unless it has that name already. Rebases onto
    origin's default branch, pushes, and opens a pull request with the commit's subject
    and body, or resumes the one open. Then merges it and tidies the checkout as
    merge-when-green does. Refuses when a tracked file has uncommitted changes. Safe to
    run again after fixing a failed check or a conflict.
    """
    ensure(ctx, requirements.GITHUB)
    root = invocation(ctx).root
    repository, github = github_session(ctx, None)
    with _exiting_on_failure(repository):
        planned = ship.plan_shipping(
            ship.read_checkout(root, pulls.default_branch(github, repository)),
            branch=branch,
            title=title,
        )
        if isinstance(planned, ship.Refusal):
            _refuse(planned)
            return
        if dry_run:
            for line in pullrequests_output.format_ship_preview(
                planned,
                merge_it=not no_merge,
            ):
                say(f"[dry-run] {line}")
            return
        result = ship.ship(
            root,
            github,
            repository,
            planned,
            merge_it=not no_merge,
            report=lambda event: say(pullrequests_output.format_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
            timeout=timeout,
        )
    _print_result(repository, result)
    if result.merge is not None:
        tidy_checkout(root, planned.branch, planned.base)


def _refuse(refusal: ship.Refusal) -> None:
    """Say why nothing ships, and exit 1 unless there was nothing to do."""
    said = pullrequests_output.format_ship_refusal(refusal)
    if refusal.kind is ship.RefusalKind.NOTHING_TO_SHIP:
        say(said)
        return
    warn(said)
    raise typer.Exit(1)


def _print_result(repository: Repository, result: ship.ShipResult) -> None:
    """Say how the shipment ended, and exit 1 when the merge it waited for did not."""
    where = f"{repository.slug}#{result.pull_number}"
    if result.merge is None:
        say(marked(Mark.OK, f"{where}: open, not merged."))
        return
    said = pullrequests_output.format_merge_outcome(result.merge)
    if not result.merge.merged:
        warn(marked(Mark.FAILED, f"{where}: not merged, {said}."))
        raise typer.Exit(1)
    say(marked(Mark.OK, f"{where}: {said}."))


@contextmanager
def _exiting_on_failure(repository: Repository) -> Generator[None]:
    """Word the errors a shipment can meet, and exit 1."""
    try:
        yield
    except GitHubError as error:
        warn(marked(Mark.FAILED, f"{repository.slug}: {error.detail}"))
        raise typer.Exit(1) from error
    except GitStepError as error:
        warn(marked(Mark.FAILED, output.format_git_step_error(error)))
        raise typer.Exit(1) from error
    except ship.RebaseError as error:
        warn(marked(Mark.FAILED, pullrequests_output.format_rebase_error(error)))
        raise typer.Exit(1) from error
