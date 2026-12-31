"""Regenerate a document's generated part, or check that it is up to date."""

from pathlib import Path, PurePosixPath
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.standards.docs.sections import SectionError, SectionErrorKind

CHECK_OPTION = Annotated[
    bool,
    typer.Option(
        "--check",
        help="Exit 1 if the document is out of date; change nothing.",
    ),
]


def write_or_check(
    path: Path,
    current: str,
    wanted: str,
    *,
    name: str,
    command: str,
    check: bool,
    shown: Path | PurePosixPath | None = None,
) -> None:
    """
    Write *wanted*, a document with its generated part *name*, over *path*; say so.

    With *check*, change nothing, and exit 1 when *current* differs, naming the
    *command* that regenerates it. *shown* is what the messages call the document,
    *path* by default.
    """
    where = shown or path
    match check, wanted == current:
        case _, True:
            say(f"The {name} in {where} is up to date.")
        case True, False:
            warn(
                f"The {name} in {where} is out of date."
                f" Run `{command}` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            path.write_text(wanted, encoding="utf-8")
            say(f"Updated the {name} in {where}.")


def describe_section_error(
    error: SectionError,
    document: Path | PurePosixPath,
    name: str,
) -> str:
    """Say why the *name* does not fit in *document*, and what to change there."""
    match error.kind:
        case SectionErrorKind.MARKERS_MISSING:
            return (
                f"{document} lacks the markers the {name} goes between: add"
                f" {error.begin_marker}, then {error.end_marker}, where it goes."
            )
        case SectionErrorKind.MARKERS_REPEATED:
            return (
                f"{document} has the markers the {name} goes between more than once:"
                f" keep one {error.begin_marker} and one {error.end_marker}."
            )
