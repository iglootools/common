import json
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from iglootools.adoption import adopt
from iglootools.claude import plugin
from iglootools.common import callers
from iglootools.docs import taskdocs
from iglootools.githubworkflows import generate

SHA = "0123456789abcdef0123456789abcdef01234567"
DOC = """# Continuous Integration

## Workflows

| Workflow | Runs on | What it runs |
|---|---|---|
| `preflight.yml` | every pull request | `mise run ci-preflight` |

Nothing gates merges.

## GitHub Config
"""


def test_the_row_goes_after_the_last_row_of_the_workflows_table() -> None:
    listed = callers.with_row(DOC, "| `new.yml` | x | y |")
    assert listed is not None
    assert (
        "| `preflight.yml` | every pull request | `mise run ci-preflight` |\n"
        "| `new.yml` | x | y |\n\nNothing gates merges."
    ) in listed


def test_no_row_without_a_workflows_table() -> None:
    assert callers.with_row("# CI\n\n## Workflows\n\nNone yet.\n", "| r |") is None
    assert callers.with_row("# CI\n\n| a |\n", "| r |") is None


def _enabled(root: Path) -> None:
    """Enable the project plugins, so a test sees the callers alone."""
    settings = root / plugin.SETTINGS
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(
        json.dumps(
            {
                "enabledPlugins": dict.fromkeys(plugin.PROJECT_PLUGINS, True),
                "extraKnownMarketplaces": {
                    plugin.MARKETPLACE: plugin.MARKETPLACE_SOURCE,
                },
            },
        ),
        encoding="utf-8",
    )


def _uv_project(root: Path) -> Path:
    _enabled(root)
    (root / "uv.lock").write_text("lock", encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs/continuous-integration.md").write_text(DOC, encoding="utf-8")
    return root


def test_a_uv_project_without_a_caller_gets_it_and_its_row(tmp_path: Path) -> None:
    root = _uv_project(tmp_path)
    found = adopt.plan(root, "4.6.0", SHA, run=_tracking("uv.lock"))
    assert sorted(path.relative_to(root).as_posix() for path in found.additions) == [
        ".github/workflows/uv-dependency-submission.yml",
        "docs/continuous-integration.md",
    ]
    assert found.changed
    row = found.additions[root / "docs/continuous-integration.md"].text
    assert _template("uv-dependency-submission.yml").row in row
    caller = found.additions[root / ".github/workflows/uv-dependency-submission.yml"]
    assert f"reusable-uv-dependency-submission.yml@{SHA} # v4.6.0" in caller.text


def test_a_generated_workflow_up_to_date_gets_nothing(tmp_path: Path) -> None:
    root = _uv_project(tmp_path)
    first = adopt.plan(root, "4.6.0", SHA, run=_tracking("uv.lock")).additions
    assert first
    for path, addition in first.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(addition.text, encoding="utf-8")
    assert adopt.plan(root, "4.6.0", SHA, run=_tracking("uv.lock")).additions == {}


def test_a_workflow_that_cannot_be_generated_is_left_alone(tmp_path: Path) -> None:
    root = _uv_project(tmp_path)
    (root / "mise.lock").write_text("lock", encoding="utf-8")
    found = adopt.plan(root, "4.6.0", SHA, run=_tracking("uv.lock", "mise.lock"))
    assert ".github/workflows/renovate-mise-lock.yml" not in [
        path.relative_to(root).as_posix() for path in found.additions
    ]


def test_every_new_workflow_gets_its_row(tmp_path: Path) -> None:
    root = _uv_project(tmp_path)
    workflow = root / ".github/workflows/preflight.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text(
        "# renovate: datasource=github-releases depName=jdx/mise\nversion: 2026.1.0\n",
        encoding="utf-8",
    )
    found = adopt.plan(
        root,
        "4.6.0",
        SHA,
        run=_tracking("uv.lock", ".github/workflows/preflight.yml"),
    )
    listing = found.additions[root / "docs/continuous-integration.md"].text
    assert _template("check-links.yml").row in listing
    assert _template("uv-dependency-submission.yml").row in listing
    links = found.additions[root / ".github/workflows/check-links.yml"].text
    assert "version: 2026.1.0" in links


def _template(name: str) -> generate.Template:
    return next(t for t in generate.TEMPLATES if t.name == name)


def _tracking(*names: str) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Answer git ls-files with *names*, and every other git command with nothing."""

    def run(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        listing = "\0".join(names) if list(command) == ["git", "ls-files", "-z"] else ""
        return subprocess.CompletedProcess(command, 0, listing, "")

    return run


def test_a_project_without_uv_lock_gets_nothing(tmp_path: Path) -> None:
    _enabled(tmp_path)
    (tmp_path / "docs").mkdir()
    assert adopt.plan(tmp_path, "4.6.0", SHA, run=_no_files).additions == {}


def _no_files(
    command: Sequence[str],
    _directory: Path,
) -> subprocess.CompletedProcess[str]:
    """Answer every git command as for a repository that tracks nothing."""
    return subprocess.CompletedProcess(command, 0, "", "")


def _with_pyproject(root: Path) -> Path:
    (root / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    return root


def test_settings_without_the_project_plugins_gain_them(tmp_path: Path) -> None:
    _with_pyproject(tmp_path)
    settings = tmp_path / plugin.SETTINGS
    settings.parent.mkdir()
    original: dict[str, object] = {
        "enabledPlugins": {plugin.PLUGIN: True},
        "extraKnownMarketplaces": {"m": {}},
    }
    settings.write_text(json.dumps(original), encoding="utf-8")
    [addition] = callers.missing_plugins(tmp_path, {}, run=_no_files).values()
    assert json.loads(addition.text) == {
        "enabledPlugins": {plugin.PLUGIN: True, plugin.TY_LSP: True},
        "extraKnownMarketplaces": {
            "m": {},
            plugin.MARKETPLACE: plugin.MARKETPLACE_SOURCE,
        },
    }


def test_a_project_without_settings_gets_them(tmp_path: Path) -> None:
    _with_pyproject(tmp_path)
    [addition] = callers.missing_plugins(tmp_path, {}, run=_no_files).values()
    assert json.loads(addition.text) == {
        "enabledPlugins": {plugin.TY_LSP: True},
        "extraKnownMarketplaces": {plugin.MARKETPLACE: plugin.MARKETPLACE_SOURCE},
    }


def test_settings_that_are_not_an_object_are_left_to_a_person() -> None:
    assert plugin.with_project_plugins("[1, 2]") is None
    assert plugin.with_project_plugins("not json") is None


def test_a_plugin_turned_off_is_turned_back_on() -> None:
    settings = json.dumps({"enabledPlugins": {plugin.TY_LSP: False}})
    enabled = plugin.with_project_plugins(settings)
    assert enabled is not None
    assert json.loads(enabled)["enabledPlugins"][plugin.TY_LSP] is True


def test_pyright_lsp_gives_way_to_ty_lsp() -> None:
    settings = json.dumps(
        {
            "enabledPlugins": {
                "pyright-lsp@claude-plugins-official": True,
                plugin.PLUGIN: True,
            },
            "extraKnownMarketplaces": {plugin.MARKETPLACE: plugin.MARKETPLACE_SOURCE},
        },
    )
    enabled = plugin.with_project_plugins(settings)
    assert enabled is not None
    assert json.loads(enabled)["enabledPlugins"] == {
        plugin.PLUGIN: True,
        plugin.TY_LSP: True,
    }


def test_a_project_without_python_only_drops_pyright_lsp(tmp_path: Path) -> None:
    settings = tmp_path / plugin.SETTINGS
    settings.parent.mkdir()
    settings.write_text(
        json.dumps({"enabledPlugins": {"pyright-lsp@claude-plugins-official": True}}),
        encoding="utf-8",
    )
    [addition] = callers.missing_plugins(tmp_path, {}, run=_no_files).values()
    assert json.loads(addition.text) == {"enabledPlugins": {}}


def test_a_project_without_python_gets_no_plugin(tmp_path: Path) -> None:
    assert callers.missing_plugins(tmp_path, {}, run=_no_files) == {}


def test_a_tracked_python_file_is_python_enough(tmp_path: Path) -> None:
    def tracks_a_script(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, "scripts/build.py\n", "")

    assert callers.manages_python(tmp_path, run=tracks_a_script)
    assert not callers.manages_python(tmp_path, run=_no_files)


def test_a_container_missing_a_recommendation_is_rewritten(tmp_path: Path) -> None:
    (tmp_path / ".vscode").mkdir()
    (tmp_path / ".vscode/extensions.json").write_text(
        '{ "recommendations": ["a.a", "b.b"] }\n',
        encoding="utf-8",
    )
    container = tmp_path / ".devcontainer/devcontainer.json"
    container.parent.mkdir()
    container.write_text(
        '{\n  "customizations": {\n    "vscode": {\n      "extensions": [\n'
        '        "a.a"\n      ]\n    }\n  }\n}\n',
        encoding="utf-8",
    )
    additions = callers.devcontainer_extensions(tmp_path, {})
    assert json.loads(additions[container].text) == {
        "customizations": {"vscode": {"extensions": ["a.a", "b.b"]}},
    }
    rewritten = {container: additions[container].text}
    assert callers.devcontainer_extensions(tmp_path, rewritten) == {}


def test_a_project_without_a_container_gets_nothing(tmp_path: Path) -> None:
    assert callers.devcontainer_extensions(tmp_path, {}) == {}


def _listing(files: Sequence[str]) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(command: Sequence[str], _root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, "\n".join(files), "")

    return run


def test_adopting_generates_the_mise_tasks_once(tmp_path: Path) -> None:
    mise = tmp_path / "mise.toml"
    mise.write_text('[tasks.lint]\nrun = [{ task = "lint-ruff" }]\n', encoding="utf-8")
    run = _listing(["mise.toml", "mise.lock"])
    additions = callers.mise_tasks(tmp_path, {}, run=run)
    text = additions[mise].text
    assert "[tasks.lint-lock-mise]" in text
    assert "lint-ruff" not in text
    assert callers.mise_tasks(tmp_path, {mise: text}, run=run) == {}


_REFERENCE = f"""\
# Building

{taskdocs.BEGIN_MARKER}

| Task | What it does |
|---|---|
| `mise run custom` | A file task, kept as it is |
| `mise run lint` | Run every lint |
| `mise run old` | Gone in the release |

{taskdocs.END_MARKER}
"""


def test_the_task_reference_follows_the_tasks_mise_toml_changes(
    tmp_path: Path,
) -> None:
    doc = tmp_path / taskdocs.TASK_DOCUMENT
    doc.parent.mkdir()
    doc.write_text(_REFERENCE, encoding="utf-8")
    before = (
        '[tasks.lint]\ndescription = "Run every lint"\n'
        '[tasks.old]\ndescription = "Gone in the release"\n'
    )
    after = (
        '[tasks.lint]\ndescription = "Run every lint"\n'
        '[tasks.fmt-ruff-imports]\ndescription = "Sort the Python imports with ruff"\n'
    )
    additions = callers.task_reference(tmp_path, before, after, {})
    assert additions[doc].kind == callers.AdditionKind.TASK_REFERENCE
    assert taskdocs.read_cells(additions[doc].text) == {
        "custom": "A file task, kept as it is",
        "fmt-ruff-imports": "Sort the Python imports with ruff",
        "lint": "Run every lint",
    }


def test_the_task_reference_is_left_alone_when_the_tasks_do_not_change(
    tmp_path: Path,
) -> None:
    doc = tmp_path / taskdocs.TASK_DOCUMENT
    doc.parent.mkdir()
    doc.write_text(_REFERENCE, encoding="utf-8")
    same = '[tasks.lint]\ndescription = "Run every lint"\n'
    assert callers.task_reference(tmp_path, same, same, {}) == {}
