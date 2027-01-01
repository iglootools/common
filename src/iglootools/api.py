"""
What a project's own development commands may import from iglootools.

Every other module may change in any release. These names are an interface that the
projects pin, like the command line: renaming one, or changing what it does, is a
breaking release (iglootools-cli.md › Import only `iglootools.api`).
"""

from collections.abc import Mapping
from functools import reduce
from pathlib import Path

import typer

from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.foundation.sizes import format_size
from iglootools.project.clean.leftovers import disk_usage
from iglootools.projectfacts.errors import ProjectError
from iglootools.projectfacts.settings import Runtime, Settings, Suite, load_settings
from iglootools.standards.docs.cliwiring import (
    CHECK_OPTION,
    describe_section_error,
    write_or_check,
)
from iglootools.standards.docs.sections import SectionError, markers, splice
from iglootools.standards.docs.tables import render_table
from iglootools.tools.git.worktreelist import worktrees

__all__ = [
    "CHECK_OPTION",
    "Mark",
    "ProjectError",
    "Runtime",
    "Settings",
    "Suite",
    "disk_usage",
    "format_size",
    "load_settings",
    "marked",
    "regenerate_sections",
    "render_table",
    "say",
    "warn",
    "worktrees",
]


def regenerate_sections(
    document: Path,
    sections: Mapping[str, str],
    *,
    name: str,
    command: str,
    check: bool,
) -> None:
    """
    Write *sections* into *document*, or with *check* only compare, and say so.

    *sections* maps the name in a section's markers (`CONFIGREF:VOLUMES`) to its
    Markdown. *name* is what the messages call them together ("config reference"), and
    *command* the project's command that regenerates them, which the markers name too.

    Raises typer.Exit(1), having written nothing, when the document is missing or lacks
    the markers, and with *check* when a section is out of date.
    """
    if not document.is_file():
        warn(f"{document} not found.")
        raise typer.Exit(1)
    current = document.read_text(encoding="utf-8")
    try:
        wanted = reduce(
            lambda text, section: _splice_section(text, *section, command),
            sections.items(),
            current,
        )
    except SectionError as error:
        warn(describe_section_error(error, document, name))
        raise typer.Exit(1) from None
    write_or_check(document, current, wanted, name=name, command=command, check=check)


def _splice_section(document: str, section: str, body: str, command: str) -> str:
    begin, end = markers(section, command)
    return splice(
        document,
        f"{begin}\n\n{body.strip('\n')}\n\n{end}",
        begin_marker=begin,
        end_marker=end,
    )
