import json
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from iglootools.adoption import callers, planning
from iglootools.foundation.versions import CommitSha, parse_version
from iglootools.standards.githubworkflows import callers as githubworkflows_callers
from iglootools.tools.claude import plugin

SHA = CommitSha("0123456789abcdef0123456789abcdef01234567")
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
    found = planning.plan(root, parse_version("4.6.0"), SHA, run=_tracking("uv.lock"))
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
    first = planning.plan(
        root,
        parse_version("4.6.0"),
        SHA,
        run=_tracking("uv.lock"),
    ).additions
    assert first
    for path, addition in first.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(addition.text, encoding="utf-8")
    assert (
        planning.plan(
            root,
            parse_version("4.6.0"),
            SHA,
            run=_tracking("uv.lock"),
        ).additions
        == {}
    )


def test_a_workflow_that_cannot_be_generated_is_left_alone(tmp_path: Path) -> None:
    root = _uv_project(tmp_path)
    (root / "mise.lock").write_text("lock", encoding="utf-8")
    found = planning.plan(
        root,
        parse_version("4.6.0"),
        SHA,
        run=_tracking("uv.lock", "mise.lock"),
    )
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
    found = planning.plan(
        root,
        parse_version("4.6.0"),
        SHA,
        run=_tracking("uv.lock", ".github/workflows/preflight.yml"),
    )
    listing = found.additions[root / "docs/continuous-integration.md"].text
    assert _template("check-links.yml").row in listing
    assert _template("uv-dependency-submission.yml").row in listing
    links = found.additions[root / ".github/workflows/check-links.yml"].text
    assert "version: 2026.1.0" in links


def _template(name: str) -> githubworkflows_callers.Template:
    return next(t for t in githubworkflows_callers.TEMPLATES if t.name == name)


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
    assert (
        planning.plan(tmp_path, parse_version("4.6.0"), SHA, run=_tracking()).additions
        == {}
    )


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
