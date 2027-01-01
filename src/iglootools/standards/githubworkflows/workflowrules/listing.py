"""The section of the CI document that lists the project's workflows."""

import re
from collections.abc import Sequence
from pathlib import Path

from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)

CI_SECTION = "Workflows"
"""The heading of the section that lists a project's workflows, at any level."""


_HEADING = re.compile(r"^(?P<level>#{1,6})\s+(?P<title>.+?)\s*$")


_LISTED_FILE = re.compile(r"`([^`/]+\.ya?ml)`")


def check_listing(
    workflows: Sequence[Path],
    doc_path: Path,
    doc: str | None,
) -> list[WorkflowFinding]:
    """
    Check that the Workflows section of *doc* lists every workflow.

    A workflow is listed when its file name appears, in backticks, in the first cell of
    a row of a table in that section. *doc* is None when the document does not exist.
    """
    rows = _ci_rows(doc.splitlines()) if doc is not None else None
    if rows is None:
        return [
            WorkflowFinding(
                doc_path,
                1,
                WorkflowRule.CI_SECTION_MISSING,
                subject=CI_SECTION,
            ),
        ]
    listed = {name: line for line, names in rows for name in names}
    names = {path.name for path in workflows}
    return [
        *(
            WorkflowFinding(
                path,
                1,
                WorkflowRule.WORKFLOW_UNLISTED,
                subject=path.name,
                expected=str(doc_path),
            )
            for path in workflows
            if path.name not in listed
        ),
        *(
            WorkflowFinding(
                doc_path,
                line,
                WorkflowRule.LISTED_WORKFLOW_MISSING,
                subject=name,
            )
            for name, line in listed.items()
            if name not in names
        ),
    ]


def _ci_rows(lines: Sequence[str]) -> list[tuple[int, list[str]]] | None:
    """
    Return the file names in the first cell of each table row of the CI section.

    Each row comes with its line number. None when the document has no such section.
    """
    start = next(
        (
            (number, len(match["level"]))
            for number, line in enumerate(lines, start=1)
            if (match := _HEADING.match(line)) is not None
            and match["title"] == CI_SECTION
        ),
        None,
    )
    if start is None:
        return None
    number, level = start
    section = [(n, line) for n, line in enumerate(lines, start=1) if n > number]
    end = next(
        (
            n
            for n, line in section
            if (match := _HEADING.match(line)) is not None
            and len(match["level"]) <= level
        ),
        len(lines) + 1,
    )
    return [
        (n, _LISTED_FILE.findall(line.split("|")[1]))
        for n, line in section
        if n < end and line.startswith("|") and line.count("|") > 1
    ]
