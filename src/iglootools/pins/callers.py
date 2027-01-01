"""
What adopting a release adds to a project, beyond moving its pins.

The workflows common generates are written as the release generates them, pinned to it
(shared-workflows.md › Generate the shared workflows' callers), and one the project
lacked is listed in the document that lists the workflows, as `repo github-workflows
lint` requires. What the setup rules fix is
iglootools.standards.setup.fixing's.
"""

import re
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import CommitSha, Version
from iglootools.projectfacts.errors import ProjectError
from iglootools.projectfacts.settings import load_settings
from iglootools.standards.checks import model
from iglootools.standards.checks.registry import generators
from iglootools.standards.githubworkflows import callers, generate, lint, rendering

_WORKFLOWS_HEADING = re.compile(r"^## Workflows\s*$")


class AdditionKind(StrEnum):
    """What adopting adds to a project's file."""

    GENERATED_WORKFLOW = auto()
    WORKFLOW_ROW = auto()


@dataclass(frozen=True)
class Addition:
    """A file's text once a caller is added to the project, and what was added."""

    text: str
    kind: AdditionKind


def with_row(document: str, row: str) -> str | None:
    """
    Return *document* with *row* after the last row of its Workflows table.

    None when it has no `## Workflows` section with a table, where a row cannot go
    without guessing; the workflow lint then reports the workflow unlisted.
    """
    lines = document.splitlines(keepends=True)
    heading = next(
        (i for i, line in enumerate(lines) if _WORKFLOWS_HEADING.match(line)),
        None,
    )
    if heading is None:
        return None
    last = None
    for index in range(heading + 1, len(lines)):
        line = lines[index]
        if line.startswith("#"):
            break
        if line.startswith("|"):
            last = index
        elif last is not None:
            break
    if last is None:
        return None
    ending = "" if lines[last].endswith("\n") else "\n"
    return "".join([*lines[: last + 1], ending, row, "\n", *lines[last + 1 :]])


def generated_workflows(
    root: Path,
    version: Version,
    sha: CommitSha,
    texts: dict[Path, str],
    *,
    run: Run = capture,
) -> dict[Path, Addition]:
    """
    Return the workflows common generates, as *version* writes them, where they differ.

    A workflow the project lacked gets its row in the document that lists the
    workflows. One that cannot be generated, or a project whose settings are invalid,
    is left as it is: its `lint-workflows` check then fails on the pull request, saying
    why. *texts* holds the files adopting already rewrites, by absolute path.
    """
    listed = run(["git", "ls-files", "-z"], root)
    try:
        context = model.read_context(
            root,
            frozenset(filter(None, listed.stdout.split("\0"))),
            load_settings(root),
        )
        found = generate.generate(
            root,
            generators.workflow_facts(context),
            pin=rendering.Pin(version, sha),
        )
    except ProjectError, rendering.GenerateError:
        return {}
    if context.is_common:
        return {}
    written = [
        workflow
        for workflow in found
        if isinstance(workflow, generate.Generated) and workflow.changed
    ]
    additions = {
        root / workflow.path: Addition(workflow.text, AdditionKind.GENERATED_WORKFLOW)
        for workflow in written
    }
    rows = [
        template.row
        for template in callers.TEMPLATES
        for workflow in written
        if workflow.current is None and workflow.path.name == template.name
    ]
    document = root / lint.listing_document(root)
    if not rows or not document.is_file():
        return additions
    current = texts.get(document) or document.read_text(encoding="utf-8")
    listed_rows = _with_rows(current, rows)
    if listed_rows is None:
        return additions
    return {**additions, document: Addition(listed_rows, AdditionKind.WORKFLOW_ROW)}


def _with_rows(document: str, rows: list[str]) -> str | None:
    """Return *document* with each of *rows* added, as with_row() adds one."""
    text: str | None = document
    for row in rows:
        text = None if text is None else with_row(text, row)
    return text
