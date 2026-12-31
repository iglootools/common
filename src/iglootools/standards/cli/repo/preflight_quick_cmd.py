"""The `iglootools repo preflight-quick` command."""

from typing import Annotated

import typer

from iglootools.project import cliwiring
from iglootools.standards.cli.repo import family_cmds


def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, cliwiring.FIX_OPTION] = False,
    dry_run: Annotated[bool, family_cmds.DRY_RUN_OPTION] = False,
) -> None:
    """Run every lint and the quick tests, each check once: `preflight --quick`."""
    family_cmds.preflight(ctx, quick=True, fix=fix, dry_run=dry_run)
