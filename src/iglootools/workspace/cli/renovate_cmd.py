"""The `iglootools workspace renovate` command."""

import json
from typing import Annotated

import typer

from iglootools import parallel, rules
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    marked,
    progress,
    rules_epilog,
    say,
    warn,
)
from iglootools.dependencies.cli import (
    MERGE_OPTION,
    merge_pulls,
    print_pulls,
    pull_json,
    pull_name,
    renovate_pulls,
)
from iglootools.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import (
    CACHE_TTL_OPTION,
    DRY_RUN_OPTION,
    REFRESH_OPTION,
)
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
    match output:
        case OutputFormat.JSON:
            emit(json.dumps([pull_json(pull) for pull in pulls], indent=2), file)
        case OutputFormat.HUMAN:
            print_pulls(pulls, file)
    for problem in [
        *problems,
        *(f"{pull_name(p)}: {p.error.detail}" for p in pulls if p.error),
    ]:
        warn(marked(Mark.FAILED, problem))
    merged_ok = (
        merge_pulls(session.github, pulls, dry_run=dry_run) if merge_them else True
    )
    if problems or any(pull.error for pull in pulls) or not merged_ok:
        raise typer.Exit(1)
