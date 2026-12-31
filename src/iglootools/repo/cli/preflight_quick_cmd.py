"""The `iglootools repo preflight-quick` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.build import cli as build_cli
from iglootools.checks.cli import family_cmds as checks_cli
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.repo.cli.app import app


@app.command(
    "preflight-quick",
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.CHECK_EACH_COMMIT),
)
def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, build_cli.FIX_OPTION] = False,
    dry_run: Annotated[bool, checks_cli.DRY_RUN_OPTION] = False,
) -> None:
    """Run every lint and the quick tests, each check once: `preflight --quick`."""
    checks_cli.preflight(ctx, quick=True, fix=fix, dry_run=dry_run)
