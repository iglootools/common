"""The `iglootools common` scope, and the groups its commands register on."""

import typer

from iglootools.cliwiring.grouping import add_group

app = typer.Typer(
    help="Maintain iglootools/common itself (in common only).",
    no_args_is_help=True,
)
release = add_group(app, "release", "Cut a release of common.")
guidelines = add_group(
    app,
    "guidelines",
    "Check the guidelines' indexes, and generate their tables.",
)
plugin = add_group(app, "plugin", "Wire the plugin into common's own sessions.")
