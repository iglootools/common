"""The `iglootools workspace setup lint` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import Mark, marked, say
from iglootools.repo import clone
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.standards.setup.cli import setupcheck
from iglootools.workspace import repositories
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session


def lint_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    fix: Annotated[bool, setupcheck.FIX_OPTION] = False,
    dry_run: Annotated[bool, setupcheck.FIX_DRY_RUN_OPTION] = False,
) -> None:
    """
    Fail when any project's own files break a rule of the project-setup guidelines.

    `repo setup lint` in every checkout the workspace has. A repository that is not
    cloned, or has no mise.toml, so is no project, is skipped. Fails if any project
    breaks a rule. With --fix, fixes each checkout as `repo setup lint --fix` does,
    and fails if anything is left.
    """
    setupcheck.require_fix_or_exit(fix=fix, dry_run=dry_run)
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    failed = False
    for repository in session.repositories:
        path = repositories.checkout_path(session.workspace, repository)
        if not clone.is_checkout(path) or not (path / "mise.toml").is_file():
            say(marked(Mark.SKIPPED, f"{repository.name}: no project here"))
            continue
        findings, lines = setupcheck.check_or_fix(
            path,
            fix=fix,
            dry_run=dry_run,
        )
        failed = failed or bool(findings)
        say(marked(Mark.FAILED if findings else Mark.OK, repository.name))
        for line in lines:
            say(f"  {line}")
    if failed:
        raise typer.Exit(1)
