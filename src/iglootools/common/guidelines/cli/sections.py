"""Regenerate a generated section of a document in common."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import typer

from iglootools.cliwiring.console import warn
from iglootools.standards.docs.cliwiring import describe_section_error, write_or_check
from iglootools.standards.docs.sections import SectionError, splice


@dataclass(frozen=True)
class Section:
    """A generated section of a document in common: what it is, and its markers."""

    name: str
    command: str
    """The command that regenerates it."""
    begin_marker: str
    end_marker: str


def regenerate_section(
    root: Path,
    document_path: PurePosixPath,
    content: str,
    section: Section,
    *,
    check: bool,
) -> None:
    """
    Write *content* over *section* of the document, or with *check* only compare.

    Exits 2 when the document is missing, and 1 when it lacks the markers, or, with
    *check*, when the section is out of date.
    """
    path = root / document_path
    if not path.exists():
        warn(f"{path} not found. Run it from iglootools/common, or pass --root.")
        raise typer.Exit(2)
    document = path.read_text(encoding="utf-8")
    try:
        wanted = splice(
            document,
            content,
            begin_marker=section.begin_marker,
            end_marker=section.end_marker,
        )
    except SectionError as error:
        warn(describe_section_error(error, document_path, section.name))
        raise typer.Exit(1) from None
    write_or_check(
        path,
        document,
        wanted,
        name=section.name,
        command=section.command,
        check=check,
        shown=document_path,
    )
