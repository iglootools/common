"""The `iglootools repo github-workflows` group, which its commands register on."""

import typer

app = typer.Typer(
    help="Lint the project's GitHub Actions workflows, and run their shared steps.",
    no_args_is_help=True,
)
