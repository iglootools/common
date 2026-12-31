"""The `iglootools common` command group, which every command registers on."""

import typer

app = typer.Typer(
    help="Maintain a project's link to iglootools/common.",
    no_args_is_help=True,
)
