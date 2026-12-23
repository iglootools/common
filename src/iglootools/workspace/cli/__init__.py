"""The `iglootools workspace` commands: work on every project of the organization."""

from typing import Annotated

import typer

from iglootools import parallel
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    progress,
    say,
    warn,
)
from iglootools.github import cli as github_cli, settings
from iglootools.github.repositories import DEFAULT_MAX_AGE, ORGANIZATION
from iglootools.workspace.cli import (
    adopt_common_cmd as adopt_common_cmd,
    checks_cmd as checks_cmd,
    clone_cmd as clone_cmd,
    init_cmd as init_cmd,
    lint_common_pins_cmd as lint_common_pins_cmd,
    lint_setup_cmd as lint_setup_cmd,
    prune_branches_cmd as prune_branches_cmd,
    renovate_cmd as renovate_cmd,
    run_cmd as run_cmd,
    status_cmd as status_cmd,
    sync_cmd as sync_cmd,
)
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import (
    CACHE_TTL_OPTION,
    DRY_RUN_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cli.session import start_session


@app.command("github-settings")
def github_settings_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    audit: Annotated[bool, github_cli.AUDIT_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Apply the GitHub settings every iglootools repository shares, to every one.

    As repo github-settings does for one repository, across the organization: reads
    every repository first, and changes none unless all could be read, then applies the
    fixes one repository after the other. Needs admin on every repository. With
    --dry-run, changes nothing and fails if any setting differs anywhere; --audit also
    prints the gh commands that would apply the fixes.
    """
    session = start_session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Reading the GitHub settings",
        [r.name for r in session.repositories],
    ) as done:
        reviewed = parallel.each(
            session.repositories,
            lambda found: settings.review(session.github, found.repository),
            on_done=lambda found, _: done(found.name),
        )
    organization = settings.check_organization(session.github, ORGANIZATION)
    if not github_cli.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=session.github,
    ):
        raise typer.Exit(1)
