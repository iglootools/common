"""The `iglootools common` commands: maintain iglootools/common."""

import typer

from iglootools.common.guidelines import cli as guidelines_cli
from iglootools.common.plugin import cli as plugin_cli
from iglootools.common.release import cli as release_cli

app = typer.Typer(
    help="Maintain iglootools/common itself (in common only).",
    no_args_is_help=True,
)
app.add_typer(release_cli.app, name="release")
app.add_typer(guidelines_cli.app, name="guidelines")
app.add_typer(plugin_cli.app, name="plugin")
