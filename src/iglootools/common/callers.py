"""
The shared workflows' callers a project must have, which adopting a release adds.

A project with a `uv.lock` calls the dependency graph submission from a workflow of its
own (shared-workflows.md › Submit a uv project's dependency graph through the shared
workflow). The caller is the same in every project but for its pin, so when one is
missing, adopting a release writes it, pinned to that release, and lists it in the
document that lists the workflows, as `github-workflows lint` requires.
"""

import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from importlib import resources
from pathlib import Path
from typing import cast

from iglootools.checks import misetasks, registry
from iglootools.common import plugin, usage
from iglootools.docs import taskdocs
from iglootools.github.client import Run, capture
from iglootools.githubworkflows import lint
from iglootools.project import ProjectError, load_settings
from iglootools.projectsetup import editor
from iglootools.projectsetup.rules import DEVCONTAINER, VSCODE_EXTENSIONS

SUBMISSION_WORKFLOW = Path(".github/workflows/uv-dependency-submission.yml")
SUBMISSION_CALLED = "reusable-uv-dependency-submission.yml"
PIN_PLACEHOLDER = "@<sha> # v<version>"
SUBMISSION_ROW = (
    "| `uv-dependency-submission.yml` | pushes to `main` that change `uv.lock`, weekly,"
    " dispatched by hand | the shared `reusable-uv-dependency-submission.yml`, which"
    " submits `uv.lock` to the dependency graph so Dependabot raises alerts for it |"
)
_WORKFLOWS_HEADING = re.compile(r"^## Workflows\s*$")


class AdditionKind(StrEnum):
    """What adopting adds to a project's file."""

    PROJECT_PLUGINS = "project-plugins"
    VSCODE_EXTENSIONS = "vscode-extensions"
    MISE_TASKS = "mise-tasks"
    TASK_REFERENCE = "task-reference"
    SUBMISSION_CALLER = "submission-caller"
    WORKFLOW_ROW = "workflow-row"
    TYPE_CHECKER = "type-checker"


@dataclass(frozen=True)
class Addition:
    """A file's text once a caller is added to the project, and what was added."""

    text: str
    kind: AdditionKind


def submission_template() -> str:
    """Return the caller shared-workflows.md shows, its pin a placeholder."""
    template = (
        resources.files("iglootools.common") / "templates" / SUBMISSION_WORKFLOW.name
    )
    return template.read_text(encoding="utf-8")


def submission_caller(version: str, sha: str) -> str:
    """Return the caller of the dependency graph submission, pinned to *version*."""
    return submission_template().replace(PIN_PLACEHOLDER, f"@{sha} # v{version}")


def calls_submission(root: Path) -> bool:
    """Whether a workflow under *root* already calls the dependency graph submission."""
    workflows = root / SUBMISSION_WORKFLOW.parent
    return any(
        SUBMISSION_CALLED in path.read_text(encoding="utf-8")
        for pattern in ("*.yml", "*.yaml")
        for path in workflows.glob(pattern)
    )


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


def missing_callers(
    root: Path,
    version: str,
    sha: str,
    texts: dict[Path, str],
) -> dict[Path, Addition]:
    """
    Return the callers *root* lacks, and the listing rows that go with them.

    *texts* holds the files adopting already rewrites, by absolute path, so a row is
    added to the listing document as adopting leaves it.
    """
    if not (root / "uv.lock").is_file() or calls_submission(root):
        return {}
    additions = {
        root / SUBMISSION_WORKFLOW: Addition(
            submission_caller(version, sha),
            AdditionKind.SUBMISSION_CALLER,
        ),
    }
    document = root / lint.listing_document(root)
    if document.is_file():
        current = texts.get(document) or document.read_text(encoding="utf-8")
        listed = with_row(current, SUBMISSION_ROW)
        if listed is not None:
            additions[document] = Addition(listed, AdditionKind.WORKFLOW_ROW)
    return additions
