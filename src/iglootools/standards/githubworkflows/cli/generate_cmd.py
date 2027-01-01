"""The `iglootools repo github-workflows generate` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, tool_settings
from iglootools.foundation import rules
from iglootools.standards.checks import model
from iglootools.standards.checks.registry import generators
from iglootools.standards.githubworkflows import generate, rendering
from iglootools.standards.githubworkflows.cli.app import app
from iglootools.standards.githubworkflows.output import describe_generate_error


@app.command("generate", epilog=rules_epilog(rules.GENERATE_CALLERS))
def generate_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when a generated workflow is missing or out of date; change"
            " nothing.",
        ),
    ] = False,
) -> None:
    """
    Write the workflows generated from iglootools/common's templates.

    The callers of the shared workflows the project's files call for: check-links.yml
    everywhere, renovate-mise-lock.yml with a mise.lock, uv-dependency-submission.yml
    with a uv.lock, release.yml in a Python package, demo.yml with a demo script,
    retry-scheduled-workflows.yml with a tool.iglootools.workflows.retry table. Each
    calls common at the release uv.lock resolved the iglootools command to, and keeps
    the mise version the file pins. `tool.iglootools.workflows.hand-written` lists
    those the project writes itself, which are left alone.
    """
    root = invocation(ctx).root
    context = model.read_context(
        root,
        generate.tracked_files(root),
        tool_settings(ctx),
    )
    try:
        found = generate.generate(
            root,
            generators.workflow_facts(context),
            pin=generate.resolve_pin(root, is_common=context.is_common),
        )
    except rendering.GenerateError as error:
        warn(describe_generate_error(error))
        raise typer.Exit(1) from None
    refused = [error for error in found if isinstance(error, rendering.GenerateError)]
    stale = [
        workflow
        for workflow in found
        if isinstance(workflow, generate.Generated) and workflow.changed
    ]
    if check:
        for workflow in stale:
            state = "is missing" if workflow.current is None else "is out of date"
            warn(f"{workflow.path} {state}.")
        if stale:
            warn(
                "Run `iglootools repo github-workflows generate`.",
            )
    else:
        for path in generate.write(root, stale):
            say(f"Wrote {path}.")
    for error in refused:
        warn(describe_generate_error(error))
    if refused or (check and stale):
        raise typer.Exit(1)
    if not stale:
        say(f"The {len(found)} generated workflow(s) are up to date.")
