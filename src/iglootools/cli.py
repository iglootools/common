"""The `iglootools` command's root: its global options and every sub-command."""

from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from iglootools.build import cli as build_cli
from iglootools.cliwiring import Invocation, say
from iglootools.common import cli as common_cli
from iglootools.demo import cli as demo_cli
from iglootools.docs import cli as docs_cli
from iglootools.githubworkflows import cli as githubworkflows_cli
from iglootools.mise import cli as mise_cli
from iglootools.preflight import cli as preflight_cli
from iglootools.python import cli as python_cli
from iglootools.repo import cli as repo_cli
from iglootools.shell import cli as shell_cli
from iglootools.workspace import cli as workspace_cli

app = typer.Typer(
    name="iglootools",
    help="Shared build and documentation tools for iglootools projects.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(docs_cli.app, name="docs")
app.add_typer(python_cli.app, name="python")
app.add_typer(demo_cli.app, name="demo")
app.add_typer(mise_cli.app, name="mise")
app.add_typer(shell_cli.app, name="shell")
app.add_typer(githubworkflows_cli.app, name="github-workflows")
app.add_typer(common_cli.app, name="common")
app.add_typer(workspace_cli.app, name="workspace")
app.add_typer(repo_cli.app, name="repo")
app.command("preflight")(preflight_cli.preflight)
# `iglootools build` is now `iglootools repo run`. Kept, hidden, for the release that
# renames it, while projects still name it; adopting that release rewrites the name in
# a project's files (common.renames). Remove it with the next release.
app.command(
    "build",
    hidden=True,
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)(build_cli.build)

# The `iglootools github` commands moved: those about workflows to github-workflows,
# those about the checkout to repo. Kept, hidden, for the release that moves them, while
# projects still name them; adopting that release rewrites the names (common.renames).
# Remove them with the next release.
_moved = typer.Typer(hidden=True, no_args_is_help=True)
_moved.command("lint", hidden=True)(githubworkflows_cli.lint_cmd)
_moved.command("checkout-release", hidden=True)(
    githubworkflows_cli.checkout_release_cmd,
)
_moved.command("link-report", hidden=True)(githubworkflows_cli.link_report_cmd)
_moved.command("merge-when-green", hidden=True)(repo_cli.merge_when_green)
_moved.command("prune-branches", hidden=True)(repo_cli.prune_branches_cmd)
app.add_typer(_moved, name="github", hidden=True)


def _print_version(*, requested: bool) -> None:
    if requested:
        say(f"iglootools {version('iglootools')}")
        raise typer.Exit


@app.callback()
def _root(
    ctx: typer.Context,
    root: Annotated[
        Path,
        typer.Option(
            "--root",
            help="Project root to work on.",
            exists=True,
            file_okay=False,
            resolve_path=True,
        ),
    ] = Path(),
    *,
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Print the version and exit.",
            callback=_print_version,
            is_eager=True,
        ),
    ] = False,
) -> None:
    ctx.obj = Invocation(root=root)


def main() -> None:
    """Run the `iglootools` command on the process's arguments; the entry point."""
    app()
