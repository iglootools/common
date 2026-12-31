"""
What adopting a release adds to a project, beyond moving its pins.

The workflows common generates are written as the release generates them, pinned to it
(shared-workflows.md › Generate the shared workflows' callers), and one the project
lacked is listed in the document that lists the workflows, as `repo github-workflows
lint` requires. So are the release's mise tasks for the checks. What the setup rules fix
is iglootools.standards.setup.fixing's.
"""

import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path
from typing import cast

from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import CommitSha, Version
from iglootools.project.errors import ProjectError
from iglootools.project.settings import load_settings
from iglootools.project.taskblock import BEGIN_PREFIX
from iglootools.standards.checks import misetasks, model
from iglootools.standards.checks.registry import assemble, generators, suites
from iglootools.standards.docs import tables as docs_tables, taskdocs
from iglootools.standards.docs.sections import splice
from iglootools.standards.workflows import callers, generate, lint, rendering

_WORKFLOWS_HEADING = re.compile(r"^## Workflows\s*$")


class AdditionKind(StrEnum):
    """What adopting adds to a project's file."""

    MISE_TASKS = auto()
    TASK_REFERENCE = auto()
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


def mise_tasks(
    root: Path,
    texts: dict[Path, str],
    *,
    run: Run = capture,
) -> dict[Path, Addition]:
    """
    Return mise.toml with the release's tasks for the checks, where they differ.

    Nothing in a project that has not generated them: they are a shorthand it may do
    without.

    The checks that apply are the release's, so a check it adds reaches the project
    with its task (mise.md › Run the checks through iglootools). *texts* holds the files
    adopting already rewrites, by absolute path.
    """
    path = root / "mise.toml"
    if not path.is_file():
        return {}
    current = texts.get(path) or path.read_text(encoding="utf-8")
    if BEGIN_PREFIX not in current:
        return {}
    listed = run(["git", "ls-files"], root)
    try:
        context = model.read_context(
            root,
            frozenset(listed.stdout.splitlines()),
            load_settings(root),
        )
        checks = assemble.available(context)
    except ProjectError, suites.UnknownNeedError, assemble.TakenNameError:
        return {}
    generated = [*misetasks.aliases(checks), *misetasks.reports(context)]
    updated = misetasks.splice(
        current,
        misetasks.render(generated),
        [alias.name for alias in generated],
    )
    if updated == current:
        return {}
    return {path: Addition(updated, AdditionKind.MISE_TASKS)}


def task_reference(
    root: Path,
    before: str,
    after: str,
    texts: dict[Path, str],
) -> dict[Path, Addition]:
    """
    Return the task reference, with the tasks mise.toml *after* changes from *before*.

    The reference in docs/building-and-testing.md lists every task with its
    description (mise.md › Generate the task reference from the task descriptions), so
    a task the release adds, renames or redescribes changes it too. Rows of the tasks
    mise.toml does not define, such as file tasks, are left as they are.
    """
    path = root / taskdocs.TASK_DOCUMENT
    if not path.is_file():
        return {}
    old, new = _described(before), _described(after)
    if old == new:
        return {}
    current = texts.get(path) or path.read_text(encoding="utf-8")
    cells = taskdocs.read_cells(current)
    if not cells:
        return {}
    kept = {name: text for name, text in cells.items() if name not in old}
    updated = splice(
        current,
        taskdocs.format_cells(
            {**kept, **{name: docs_tables.cell(text) for name, text in new.items()}},
        ),
        begin_marker=taskdocs.BEGIN_MARKER,
        end_marker=taskdocs.END_MARKER,
    )
    if updated == current:
        return {}
    return {path: Addition(updated, AdditionKind.TASK_REFERENCE)}


def _described(mise_toml: str) -> dict[str, str]:
    """Return the tasks *mise_toml* defines and shows, each with its description."""
    tasks = cast("dict[str, object]", tomllib.loads(mise_toml).get("tasks", {}))
    tables = {
        name: cast("dict[str, object]", task)
        for name, task in tasks.items()
        if isinstance(task, dict)
    }
    return {
        name: str(table.get("description", "")).strip()
        for name, table in tables.items()
        if not table.get("hide", False)
    }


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
