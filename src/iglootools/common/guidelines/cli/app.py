"""The `iglootools common guidelines` group, which its commands register on."""

import typer

app = typer.Typer(
    help="Check the guidelines' indexes, and generate their tables.",
    no_args_is_help=True,
)
