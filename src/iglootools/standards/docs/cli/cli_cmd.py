"""The `iglootools repo docs cli` command."""

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import project, relative_path
from iglootools.foundation import rules
from iglootools.standards.docs import clidocs
from iglootools.standards.docs.cli.app import app
from iglootools.standards.docs.cliwiring import CHECK_OPTION


@app.command("cli", epilog=rules_epilog(rules.GENERATE_REFERENCES))
def cli_reference(
    ctx: typer.Context,
    *,
    check: CHECK_OPTION = False,
) -> None:
    """
    Regenerate the CLI reference from the project's Typer app.

    Runs `typer <cli-module> utils docs` in the project's environment, so the module
    must be importable there.
    """
    proj = project(ctx)
    document = proj.docs.cli_reference
    shown = relative_path(document, proj.root)
    try:
        expected = clidocs.generate(
            clidocs.typer_docs_command(proj.docs.cli_module, proj.docs.cli_name),
        )
    except clidocs.ClidocsError as error:
        warn(f"typer utils docs failed for {proj.docs.cli_module}:\n{error.detail}")
        raise typer.Exit(1) from None
    current = document.read_text(encoding="utf-8") if document.exists() else ""

    if check:
        if current != expected:
            warn(f"The CLI reference in {shown} is out of date.")
            warn("Run `iglootools repo docs cli` to regenerate.")
            raise typer.Exit(1)
        say(f"The CLI reference in {shown} is up to date.")
    elif current != expected:
        document.parent.mkdir(parents=True, exist_ok=True)
        document.write_text(expected, encoding="utf-8")
        say(f"Updated {shown}")
    else:
        say(f"{shown} is already up to date.")
