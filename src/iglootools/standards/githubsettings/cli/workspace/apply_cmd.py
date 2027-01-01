"""The `iglootools workspace github-settings apply` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    progress,
    say,
    warn,
)
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.foundation import parallel
from iglootools.services.github.repositories import DEFAULT_MAX_AGE, ORGANIZATION
from iglootools.standards.githubsettings import (
    organization as settings_organization,
    review,
)
from iglootools.standards.githubsettings.cli import settingsreview
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session


def apply_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    audit: Annotated[bool, settingsreview.AUDIT_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Apply the GitHub settings every iglootools repository shares, to every one.

    As `repo github-settings apply` does for one repository, across the organization:
    reads every repository first, and changes none unless all could be read, then
    applies the fixes one repository after the other. Needs admin on every repository.
    With --dry-run, changes nothing and fails if any setting differs anywhere; --audit
    also prints the gh commands that would apply the fixes.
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
    if not settingsreview.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=session.github,
    ):
        raise typer.Exit(1)
