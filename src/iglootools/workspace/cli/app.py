"""The `iglootools workspace` command group, which every command registers on."""

import typer

app = typer.Typer(
    help="Work on every repository of the organization, checked out in the workspace.",
    no_args_is_help=True,
)
