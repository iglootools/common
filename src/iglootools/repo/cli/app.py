"""The `iglootools repo` command group, which every command registers on."""

import typer

app = typer.Typer(
    help="Work on the repository at --root, as workspace does on every one.",
    no_args_is_help=True,
)
