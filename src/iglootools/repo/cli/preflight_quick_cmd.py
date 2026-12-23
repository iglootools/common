"""The `iglootools repo preflight-quick` command."""

from typing import Annotated

import typer

from iglootools.build import cli as build_cli
from iglootools.checks import cli as checks_cli
from iglootools.repo.cli.app import app


@app.command("preflight-quick")
def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, build_cli.FIX_OPTION] = False,
    dry_run: Annotated[bool, checks_cli.DRY_RUN_OPTION] = False,
) -> None:
    """Run every lint and the quick tests, each check once: `preflight --quick`."""
    checks_cli.preflight(ctx, quick=True, fix=fix, dry_run=dry_run)
