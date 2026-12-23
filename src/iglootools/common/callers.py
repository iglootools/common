"""
What adopting a release adds to a project, beyond moving its pins.

The workflows common generates are written as the release generates them, pinned to it
(shared-workflows.md › Generate the shared workflows' callers), and one the project
lacked is listed in the document that lists the workflows, as `github-workflows lint`
requires. So are the release's mise tasks for the checks, the plugins a project with
Python enables, and the extensions its dev container installs.
"""

import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast

from iglootools.checks import misetasks, registry
from iglootools.common import plugin
from iglootools.docs import taskdocs, usage
from iglootools.github.client import Run, capture
from iglootools.githubworkflows import generate, lint
from iglootools.project import ProjectError, load_settings
from iglootools.projectsetup import editor
from iglootools.projectsetup.rules import DEVCONTAINER, VSCODE_EXTENSIONS

_WORKFLOWS_HEADING = re.compile(r"^## Workflows\s*$")


class AdditionKind(StrEnum):
    """What adopting adds to a project's file."""

    PROJECT_PLUGINS = "project-plugins"
    VSCODE_EXTENSIONS = "vscode-extensions"
    MISE_TASKS = "mise-tasks"
    TASK_REFERENCE = "task-reference"
    GENERATED_WORKFLOW = "generated-workflow"
    WORKFLOW_ROW = "workflow-row"
    TYPE_CHECKER = "type-checker"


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


def manages_python(root: Path, *, run: Run = capture) -> bool:
    """Whether *root* has a pyproject.toml, or git tracks a `.py` file under it."""
    if (root / "pyproject.toml").is_file():
        return True
    listed = run(["git", "ls-files", "--", "*.py"], root)
    return listed.returncode == 0 and bool(listed.stdout.strip())


def missing_plugins(
    root: Path,
    texts: dict[Path, str],
    *,
    run: Run = capture,
) -> dict[Path, Addition]:
    """
    Return `.claude/settings.json` enabling the project plugins, where needed.

    Only a project that contains or manages Python code gets them; any project drops
    the retired ones. *texts* holds the files adopting already rewrites, by absolute
    path.
    """
    python = manages_python(root, run=run)
    path = root / plugin.SETTINGS
    if not python and not path.is_file():
        return {}
    current = texts.get(path) or (
        path.read_text(encoding="utf-8") if path.is_file() else None
    )
    enabled = plugin.with_project_plugins(
        current,
        plugin.PROJECT_PLUGINS if python else (),
    )
    if enabled is None:
        return {}
    return {path: Addition(enabled, AdditionKind.PROJECT_PLUGINS)}


def devcontainer_extensions(
    root: Path,
    texts: dict[Path, str],
) -> dict[Path, Addition]:
    """
    Return the dev container installing the recommended extensions, where it does not.

    It installs exactly what `.vscode/extensions.json` recommends (ide.md › Install
    the recommended extensions in the dev container). *texts* holds the files adopting
    already rewrites, by absolute path.
    """
    container, extensions = root / DEVCONTAINER, root / VSCODE_EXTENSIONS
    if not container.is_file() or not extensions.is_file():
        return {}
    current = texts.get(container) or container.read_text(encoding="utf-8")
    recommended = texts.get(extensions) or extensions.read_text(encoding="utf-8")
    rewritten = editor.with_extensions(current, editor.recommendations(recommended))
    if rewritten is None:
        return {}
    return {container: Addition(rewritten, AdditionKind.VSCODE_EXTENSIONS)}


def mise_tasks(
    root: Path,
    texts: dict[Path, str],
    *,
    run: Run = capture,
) -> dict[Path, Addition]:
    """
    Return mise.toml with the release's tasks for the checks, where they differ.

    The checks that apply are the release's, so a check it adds reaches the project
    with its task (mise.md › Run the checks through iglootools). *texts* holds the files
    adopting already rewrites, by absolute path.
    """
    path = root / "mise.toml"
    if not path.is_file():
        return {}
    listed = run(["git", "ls-files"], root)
    try:
        context = registry.read_context(
            root,
            frozenset(listed.stdout.splitlines()),
            load_settings(root),
        )
        checks = registry.available(context)
    except ProjectError, registry.UnknownNeedError:
        return {}
    generated = misetasks.aliases(checks)
    current = texts.get(path) or path.read_text(encoding="utf-8")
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
    updated = usage.splice(
        current,
        taskdocs.format_cells(
            {**kept, **{name: usage.cell(text) for name, text in new.items()}},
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
    version: str,
    sha: str,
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
        context = registry.read_context(
            root,
            frozenset(filter(None, listed.stdout.split("\0"))),
            load_settings(root),
        )
        found = generate.generate(
            root,
            registry.workflow_facts(context),
            pin=generate.Pin(version, sha),
        )
    except ProjectError, generate.GenerateError:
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
        for template in generate.TEMPLATES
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
