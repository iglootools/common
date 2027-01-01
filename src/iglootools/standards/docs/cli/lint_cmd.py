"""The `iglootools repo docs lint` command."""

from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import (
    invocation,
    project,
    tool_settings,
)
from iglootools.foundation import rules
from iglootools.projectfacts.shipped import read_shipped
from iglootools.services.github.client import GitHubError, origin_repository
from iglootools.standards.docs.cli.app import app
from iglootools.standards.docs.doclint import (
    check as doclint_check,
    model,
)
from iglootools.standards.docs.output import format_doc_finding
from iglootools.tools.git.local import GitStepError, git


def _default_branch_adr(root: Path) -> str | None:
    """Return the decision log as origin's default branch has it, or None."""
    try:
        ref = git(root, "rev-parse", "--abbrev-ref", "origin/HEAD").strip()
    except GitStepError:
        ref = "origin/main"
    try:
        return git(root, "show", f"{ref}:{model.ADR}")
    except GitStepError:
        return None


@app.command("lint", epilog=rules_epilog(rules.DOCS_LINT))
def lint_docs(
    ctx: typer.Context,
    *,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude",
            metavar="GLOB",
            help="Leave the Markdown files matching GLOB, relative to the project root,"
            " unchecked, such as a site's pages (`content/**`), beside"
            " tool.iglootools.docs.lint-exclude. Repeat for several.",
        ),
    ] = None,
) -> None:
    """
    Check the project's Markdown against the documentation guidelines.

    The documents every project has, and those its code calls for; the form of its
    guidelines files; the sections of AGENTS.md, CONTRIBUTING.md, the guidelines entry
    file and the testing strategy, in the templates' order; the shape of each exception,
    rule and decision; inflated words; that domain, architecture and internals link each
    other; and that every relative link and anchor leads somewhere. A finding
    is silenced by an HTML comment, <!-- iglootools: ignore=<rule> <reason> -->, on its
    line or the one above.
    """
    root = invocation(ctx).root
    tracked = git(root, "ls-files").splitlines()
    try:
        repository: str | None = origin_repository(root).slug
    except GitHubError:
        repository = None
    proj = project(ctx)
    docs = model.read_docs(
        root,
        tracked,
        is_common=proj.name == model.COMMON_PACKAGE,
        repository=repository,
        adr_on_default_branch=_default_branch_adr(root),
        shipped=read_shipped(root, frozenset(tracked)),
        cli_reference=proj.docs.cli_reference.relative_to(proj.root).as_posix(),
        architecture=proj.docs.architecture.relative_to(proj.root).as_posix(),
        exclude=[*tool_settings(ctx).docs_lint_exclude, *(exclude or [])],
    )
    findings = doclint_check.check_docs(docs)
    for finding in findings:
        say(format_doc_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(f"✓ {len(docs.files)} Markdown file(s) follow the documentation guidelines.")
