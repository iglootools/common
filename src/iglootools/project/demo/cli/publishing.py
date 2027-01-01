"""The options both `demo publish` commands take."""

import typer

NO_MERGE_OPTION = typer.Option(
    "--no-merge",
    help="Open each pull request, do not merge it.",
)

DRY_RUN_OPTION = typer.Option(
    "--dry-run",
    "-n",
    help="Say what would be done; record, upload and change nothing.",
)
