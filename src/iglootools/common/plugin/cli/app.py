"""The `iglootools common plugin` group, which its commands register on."""

import typer

app = typer.Typer(
    help="Wire the plugin into common's own sessions.",
    no_args_is_help=True,
)
