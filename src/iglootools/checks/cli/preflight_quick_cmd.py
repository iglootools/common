"""The `iglootools repo preflight-quick` command."""

from typing import Annotated

import typer

from iglootools.checks.cli import family_cmds as checks_cli
from iglootools.project import cliwiring


def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, cliwiring.FIX_OPTION] = False,
    dry_run: Annotated[bool, checks_cli.DRY_RUN_OPTION] = False,
) -> None:
    """Run every lint and the quick tests, each check once: `preflight --quick`."""
    checks_cli.preflight(ctx, quick=True, fix=fix, dry_run=dry_run)
