"""The `iglootools repo docs` command group, which every command registers on."""

import typer

app = typer.Typer(
    help="Generate documentation from the project and check that it is up to date.",
    no_args_is_help=True,
)
