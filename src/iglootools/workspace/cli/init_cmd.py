"""The `iglootools workspace init` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, invocation, tool_runner
from iglootools.github.cliwiring.session import github_client
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.workspace import setup as workspace_setup
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.setup import print_setup, set_up_workspace
from iglootools.workspace.location import SENTINEL


@app.command("init", epilog=rules_epilog(rules.THE_WORKSPACE))
def init_cmd(
    ctx: typer.Context,
    *,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Set the current directory, or --root, up as the iglootools workspace.

    Creates .iglootools-workspace/, which marks the workspace and holds what the
    commands reuse, and sets the workspace up as a project without Python of
    its own: a pyproject.toml pinning iglootools to common's newest release and a
    mise.toml from common's, installed with uv, so `iglootools` works there bare;
    and a .claude/settings.json enabling the iglootools plugin, which sync installs.
    Safe to run again; workspace sync keeps the files on the newest release. Refuses
    inside a git checkout, which is a project, not the directory that holds them.
    Clones nothing: `iglootools workspace sync` does, next.
    """
    root = invocation(ctx).root
    if (root / ".git").exists():
        warn(
            f"{root} is a git checkout. Run `iglootools workspace init` in the "
            "directory that holds the checkouts, or pass --root.",
        )
        raise typer.Exit(2)
    ensure(ctx, requirements.GITHUB)
    marker = (
        []
        if (root / SENTINEL).is_dir()
        else [
            workspace_setup.SetupStep(
                workspace_setup.SetupStepKind.CREATE,
                name=SENTINEL,
            ),
        ]
    )
    created = (
        marker
        if dry_run
        else workspace_setup.set_up(
            root,
            marker,
            run=tool_runner(),
        ).done
    )
    setup = set_up_workspace(root, github_client(ctx), version=None, dry_run=dry_run)
    print_setup(
        workspace_setup.SetupResult([*created, *setup.done], setup.problems),
        dry_run=dry_run,
    )
    if setup.problems:
        raise typer.Exit(1)
    say("Next: `iglootools workspace sync`, to clone the organization's repositories.")
