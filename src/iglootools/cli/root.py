"""The `iglootools` command's root: its global options and every sub-command."""

from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from iglootools.cli import repo, workspace
from iglootools.cliwiring.console import say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import Invocation
from iglootools.common import cli as common_cli
from iglootools.foundation import rules
from iglootools.preflight import cli as preflight_cli

app = typer.Typer(
    name="iglootools",
    help="Shared build and documentation tools for iglootools projects.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(common_cli.app, name="common")
app.add_typer(workspace.app, name="workspace")
app.add_typer(repo.app, name="repo")
app.command("doctor", epilog=rules_epilog(rules.MACHINE_REQUIREMENTS))(
    preflight_cli.doctor,
)


def _print_version(*, requested: bool) -> None:
    if requested:
        say(f"iglootools {version('iglootools')}")
        raise typer.Exit


@app.callback()
def _root(
    ctx: typer.Context,
    root: Annotated[
        Path,
        typer.Option(
            "--root",
            help="Project root to work on.",
            exists=True,
            file_okay=False,
            resolve_path=True,
        ),
    ] = Path(),
    *,
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Print the version and exit.",
            callback=_print_version,
            is_eager=True,
        ),
    ] = False,
) -> None:
    ctx.obj = Invocation(root=root)


def main() -> None:
    """Run the `iglootools` command on the process's arguments; the entry point."""
    app()
