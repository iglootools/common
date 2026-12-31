"""The `iglootools github-workflows` command group, which every command registers on."""

import typer

app = typer.Typer(
    help="Lint the project's GitHub Actions workflows, and run their shared steps.",
    no_args_is_help=True,
)
