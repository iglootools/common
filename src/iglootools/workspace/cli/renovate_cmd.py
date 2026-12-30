"""The `iglootools workspace renovate` command."""

from typing import Annotated

import typer

from iglootools import parallel, rules
from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    progress,
    say,
    warn,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.dependencies.cliwiring import (
    MERGE_OPTION,
    finish_renovate,
    renovate_pulls,
)
from iglootools.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cli.session import start_session


@app.command(
    "renovate",
    epilog=rules_epilog(rules.DEPENDENCY_AUTOMATION, rules.WORK_ACROSS_PROJECTS),
)
def renovate_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    merge_them: Annotated[bool, MERGE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List the open Renovate and Dependabot pull requests, and merge them.

    Across the organization: Renovate's routine updates and Dependabot's security
    updates. Each comes with the dependencies it updates, as its description lists
    them (the first few; JSON gives them all), and what merge-when-green would do
    next: merge, wait for its checks, or refuse, and why. With --merge, merges every
    one it would not refuse, once its checks pass, deleting its branch: the
    repositories at once, the pull requests of one repository one after the other.
    Fails if one could not be read, or was not merged.
    """
    session = start_session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Reading the Renovate and Dependabot pull requests",
        [r.name for r in session.repositories],
    ) as done:
        found = parallel.each(
            session.repositories,
            lambda repository: renovate_pulls(session.github, repository),
            on_done=lambda repository, _: done(repository.name),
        )
    pulls = [pull for pulls, _ in found for pull in pulls]
    problems = [problem for _, problem in found if problem]
    if not finish_renovate(
        session.github,
        pulls,
        problems,
        merge_them=merge_them,
        dry_run=dry_run,
        output=output,
        file=file,
    ):
        raise typer.Exit(1)
