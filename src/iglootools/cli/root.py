"""The `iglootools` command's root: its global options and every sub-command."""

from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from iglootools.cli import python, repo, workspace
from iglootools.cliwiring.console import say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import Invocation
from iglootools.common import cli as common_cli
from iglootools.foundation import rules
from iglootools.preflight import cli as preflight_cli
from iglootools.project.clean import cli as clean_cli
from iglootools.project.cli import mise as mise_cli
from iglootools.project.demo import cli as demo_cli
from iglootools.standards.docs import cli as docs_cli
from iglootools.standards.shell import cli as shell_cli
from iglootools.standards.workflows import cli as workflows_cli

app = typer.Typer(
    name="iglootools",
    help="Shared build and documentation tools for iglootools projects.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(docs_cli.app, name="docs")
app.add_typer(python.app, name="python")
app.add_typer(demo_cli.app, name="demo")
app.add_typer(mise_cli.app, name="mise")
app.add_typer(shell_cli.app, name="shell")
app.add_typer(workflows_cli.app, name="github-workflows")
app.add_typer(common_cli.app, name="common")
app.add_typer(workspace.app, name="workspace")
app.add_typer(repo.app, name="repo")
app.command("preflight", epilog=rules_epilog(rules.MACHINE_REQUIREMENTS))(
    preflight_cli.preflight,
)
app.command("clean", epilog=rules_epilog(rules.CLEAN))(clean_cli.clean)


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
