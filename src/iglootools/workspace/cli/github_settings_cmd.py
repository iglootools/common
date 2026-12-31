"""The `iglootools workspace github-settings` command."""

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
from iglootools.github.cliwiring import settings as settings_wiring
from iglootools.github.repositories import DEFAULT_MAX_AGE, ORGANIZATION
from iglootools.github.settings import organization as settings_organization, review
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cli.session import start_session


@app.command("github-settings", epilog=rules_epilog(rules.GITHUB_SETTINGS))
def github_settings_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    audit: Annotated[bool, settings_wiring.AUDIT_OPTION] = False,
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
            lambda found: review.review(session.github, found.repository),
            on_done=lambda found, _: done(found.name),
        )
    organization = settings_organization.check_organization(
        session.github,
        ORGANIZATION,
    )
    if not settings_wiring.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=session.github,
    ):
        raise typer.Exit(1)
