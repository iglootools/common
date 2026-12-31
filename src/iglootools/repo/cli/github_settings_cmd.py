"""The `iglootools repo github-settings` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import (
    FILE_OPTION,
    OUTPUT_OPTION,
    OutputFormat,
    spinning,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION
from iglootools.github.cliwiring import settings as settings_wiring
from iglootools.github.cliwiring.session import REPO_OPTION, github_session
from iglootools.github.settings import organization as settings_organization, review
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.repo.cli.app import app


@app.command("github-settings", epilog=rules_epilog(rules.GITHUB_SETTINGS))
def github_settings_cmd(
    ctx: typer.Context,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    audit: Annotated[bool, settings_wiring.AUDIT_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Apply the GitHub settings every iglootools repository shares, to this one.

    The default branch and release tag rulesets, Dependabot alerts and security
    updates, private vulnerability reporting and a read-only workflow token, set where
    they differ; and checks, without changing them, the Renovate lock secrets and the
    organization's Renovate apps. What differs between repositories is read from the
    default branch: the jobs preflight.yml requires, and the release tag prefixes in
    pyproject.toml's tool.iglootools.github. Needs admin on the repository. With
    --dry-run, changes nothing and fails if anything differs, which makes it the check
    that the settings are in place. --audit also prints the gh commands that would
    apply the fixes, for applying them yourself.
    """
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    with spinning(f"Reading the GitHub settings of {repository.name}"):
        reviewed = [review.review(github, repository)]
        organization = settings_organization.check_organization(
            github,
            repository.owner,
        )
    if not settings_wiring.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=github,
    ):
        raise typer.Exit(1)
