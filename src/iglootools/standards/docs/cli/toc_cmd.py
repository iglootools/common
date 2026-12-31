"""The `iglootools repo docs toc` command."""

from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, relative_path, tool_settings
from iglootools.foundation import rules
from iglootools.standards.docs import toc as tocs
from iglootools.standards.docs.cli.app import app


class AddWithCheckError(typer.BadParameter):
    """--add was given with --check, which changes nothing."""

    def __init__(self) -> None:
        """Build the error; it has no fields."""
        super().__init__("--add changes files, so it cannot be used with --check.")


def _describe_toc_error(error: tocs.TocError, root: Path) -> str:
    where = relative_path(error.path, root) if error.path else "<input>"
    match error.kind:
        case tocs.TocErrorKind.NO_SECTIONS:
            return f"{where}: no ## or ### heading to put a table of contents before."


@app.command(epilog=rules_epilog(rules.TABLE_OF_CONTENTS))
def toc(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="List missing, duplicated and out-of-date tables of contents and "
            "exit 1; change nothing.",
        ),
    ] = False,
    add: Annotated[
        list[Path] | None,
        typer.Option(
            "--add",
            metavar="FILE",
            help="Give FILE an empty table of contents first, even if it is exempt. "
            "Repeat for several files.",
        ),
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude",
            metavar="GLOB",
            help="Let files matching GLOB, relative to the project root, go without a "
            "table of contents (`content/**`), beside tool.iglootools.docs"
            " toc-exclude. Repeat for several globs.",
        ),
    ] = None,
    min_lines: Annotated[
        int,
        typer.Option(
            "--min-lines",
            metavar="N",
            help="Require a table of contents only in documents of at least N lines.",
        ),
    ] = tocs.MIN_LINES,
) -> None:
    """
    Give every Markdown document a table of contents, and keep each one up to date.

    Every Markdown file git tracks under the project root that has a ## or ### heading
    and runs to --min-lines lines needs one block between <!-- toc --> and <!-- tocstop
    -->, filled from those headings. A shorter file's block, if it has one, is kept up
    to date. Exempt: AGENTS.md, CLAUDE.md and SKILL.md, which agents read whole; whole
    generated files, which start with <!-- AUTO-GENERATED; and files matching --exclude.
    Without --check, a missing block is added.
    """
    root = invocation(ctx).root
    if check and add is not None:
        raise AddWithCheckError
    try:
        for path in add or []:
            tocs.add_block(path)
    except tocs.TocError as error:
        warn(_describe_toc_error(error, root))
        raise typer.Exit(1) from None

    found = tocs.survey(
        root,
        [*tool_settings(ctx).toc_exclude, *(exclude or [])],
        min_lines,
    )
    for path in found.duplicated:
        warn(
            f"More than one table of contents: {relative_path(path, root)}; "
            "remove all but the first.",
        )
    if check:
        out_of_date = tocs.stale(found.with_toc)
        for path in found.missing:
            warn(f"No table of contents: {relative_path(path, root)}")
        for path in out_of_date:
            warn(f"Out of date: {relative_path(path, root)}")
        if found.missing or out_of_date:
            warn(
                "Run `iglootools repo docs toc` to add and regenerate them, or exempt"
                " a file with --exclude.",
            )
        if found.missing or out_of_date or found.duplicated:
            raise typer.Exit(1)
        say(f"{len(found.with_toc)} table(s) of contents up to date.")
    else:
        for path in found.missing:
            tocs.add_block(path)
            say(f"Added a table of contents to {relative_path(path, root)}")
        changed = tocs.regenerate([*found.with_toc, *found.missing])
        for path in changed:
            if path not in found.missing:
                say(f"Updated {relative_path(path, root)}")
        if not changed:
            say(f"{len(found.with_toc)} table(s) of contents already up to date.")
        if found.duplicated:
            raise typer.Exit(1)
