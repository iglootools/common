import json
from pathlib import Path

from iglootools.standards.docs.sections import splice
from iglootools.standards.docs.taskdocs import (
    BEGIN_MARKER,
    END_MARKER,
    TaskRow,
    format_table,
    project_tasks,
    undescribed,
)


def _listing(*tasks: tuple[str, str, str, bool]) -> str:
    return json.dumps(
        [
            {"name": name, "description": description, "source": source, "hide": hide}
            for name, description, source, hide in tasks
        ],
    )


def test_project_tasks_keeps_only_the_projects_visible_tasks(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    listing = _listing(
        ("lint", "Run every lint", str(root / "mise.toml"), False),
        ("renovate-dry-run", "List updates", str(root / "mise-tasks/r"), False),
        ("secret", "Hidden", str(root / "mise.toml"), True),
        ("mine", "Personal", str(root / "mise.local.toml"), False),
        ("workspace", "Above", str(tmp_path / "mise.toml"), False),
        ("global", "Everywhere", "/home/me/.config/mise/config.toml", False),
    )
    assert project_tasks(listing, root) == [
        TaskRow("lint", "Run every lint"),
        TaskRow("renovate-dry-run", "List updates"),
    ]


def test_a_task_without_a_description_is_reported(tmp_path: Path) -> None:
    listing = json.dumps(
        [{"name": "build", "source": str(tmp_path / "mise.toml"), "hide": False}],
    )
    rows = project_tasks(listing, tmp_path)
    assert undescribed(rows) == ["build"]


def test_the_table_is_sorted_and_escapes_markdown_outside_code() -> None:
    table = format_table(
        [
            TaskRow("test", "Run the tests"),
            TaskRow("lint-fmt", "Check every file (fix with `mise run fmt`) | lint-*"),
        ],
    )
    lines = table.splitlines()
    assert lines[0] == BEGIN_MARKER
    assert lines[-1] == END_MARKER
    escaped = "Check every file (fix with `mise run fmt`) \\| lint-\\*"
    assert lines[4:6] == [
        f"| `mise run lint-fmt` | {escaped} |",
        "| `mise run test` | Run the tests |",
    ]


def test_the_table_replaces_what_lies_between_its_own_markers() -> None:
    document = f"# Building\n\n{BEGIN_MARKER}\nold\n{END_MARKER}\n\nMore.\n"
    table = format_table([TaskRow("lint", "Run every lint")])
    spliced = splice(
        document,
        table,
        begin_marker=BEGIN_MARKER,
        end_marker=END_MARKER,
    )
    assert spliced == f"# Building\n\n{table}\n\nMore.\n"
