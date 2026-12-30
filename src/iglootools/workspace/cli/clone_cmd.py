"""The `iglootools workspace clone` command."""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools import parallel, rules
from iglootools.checkout import clone, output as checkout_output
from iglootools.cliwiring.console import Mark, marked, progress, say, tally, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
    OrganizationRepository,
)
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cli.session import start_session


@app.command(
    "clone",
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS, rules.THE_WORKSPACE),
)
def clone_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    fetch: Annotated[
        bool,
        typer.Option(
            "--fetch/--no-fetch",
            help="Fetch the repositories already cloned, pruning stale remote refs.",
        ),
    ] = True,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Clone every repository of the organization the workspace lacks, and fetch the rest.

    Clones over SSH, or over HTTPS when every checkout already there uses it, into
    <workspace>/<repository>. Reports a directory there that is not a checkout, or
    whose origin is another repository, and leaves it alone. Archived repositories are
    skipped.
    """
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    results = clone_all(
        session.workspace,
        session.repositories,
        fetch=fetch,
        dry_run=dry_run,
    )
    if not _print_clone(results, dry_run=dry_run):
        raise typer.Exit(1)


def clone_all(
    workspace: Path,
    repositories: Sequence[OrganizationRepository],
    *,
    fetch: bool,
    dry_run: bool,
) -> list[clone.CloneResult]:
    """Clone or fetch each of *repositories* at once, as the clone command does."""
    protocol = clone.infer_protocol(clone.existing_origins(workspace, repositories))
    with progress(
        "Cloning and fetching" if fetch else "Cloning",
        [r.name for r in repositories],
    ) as done:
        return parallel.each(
            repositories,
            lambda repository: clone.clone_one(
                workspace,
                repository,
                protocol,
                fetch=fetch,
                dry_run=dry_run,
            ),
            on_done=lambda repository, _: done(repository.name),
        )


def _print_clone(results: Sequence[clone.CloneResult], *, dry_run: bool) -> bool:
    """Print what clone did to each repository; tell whether none failed."""
    label = "[dry-run] " if dry_run else ""
    for result in results:
        match result.action:
            case clone.CloneAction.CLONED:
                did = "Would clone" if dry_run else "Cloned"
                say(Text.assemble(label, marked(Mark.OK, f"{did} {result.name}")))
            case clone.CloneAction.FETCHED:
                did = "Would fetch" if dry_run else "Fetched"
                say(Text.assemble(label, marked(Mark.OK, f"{did} {result.name}")))
            case clone.CloneAction.PRESENT:
                say(marked(Mark.SKIPPED, f"{result.name}: already cloned"))
            case clone.CloneAction.FAILED:
                failure = (
                    checkout_output.format_clone_failure(result.failure)
                    if result.failure
                    else ""
                )
                warn(marked(Mark.FAILED, f"{result.name}: {failure}"))
    counts = Counter(result.action for result in results)
    summary = tally(
        [
            (counts[clone.CloneAction.CLONED], "cloned", Mark.OK),
            (counts[clone.CloneAction.FETCHED], "fetched", Mark.OK),
            (counts[clone.CloneAction.FAILED], "failed", Mark.FAILED),
        ],
    )
    say(Text.assemble(label, summary, "."))
    return not counts[clone.CloneAction.FAILED]
