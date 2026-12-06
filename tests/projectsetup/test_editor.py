import json
from pathlib import Path

from iglootools.projectsetup import jsonc
from iglootools.projectsetup.check import check_project
from iglootools.projectsetup.editor import formatters
from iglootools.projectsetup.rules import SetupRule, read_project

EXTENSIONS = (
    "{\n  // what VSCode offers to install\n"
    '  "recommendations": ["dprint.dprint", "rvben.rumdl",],\n}\n'
)
SETTINGS = (
    '{\n  "[json]": { "editor.defaultFormatter": "dprint.dprint" },\n'
    '  "[markdown]": { "editor.defaultFormatter": "rvben.rumdl" },\n}\n'
)


def _container(extensions: list[str], *, settings: bool = False) -> str:
    vscode: dict[str, object] = {"extensions": extensions}
    if settings:
        vscode["settings"] = {"editor.tabSize": 2}
    body = json.dumps({"customizations": {"vscode": vscode}}, indent=2)
    return "// A dev container\n" + body + "\n"


def _rules(tmp_path: Path, **files: str) -> list[SetupRule]:
    contents = {
        ".vscode/extensions.json": EXTENSIONS,
        ".vscode/settings.json": SETTINGS,
        **files,
    }
    for name, text in contents.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    project = read_project(tmp_path, list(contents))
    editor_rules = {
        SetupRule.FORMATTER_RECOMMENDED,
        SetupRule.DEVCONTAINER_EXTENSIONS,
        SetupRule.DEVCONTAINER_SETTINGS,
        SetupRule.INVALID_IGNORE,
    }
    return [f.rule for f in check_project(project) if f.rule in editor_rules]


def test_jsonc_drops_comments_and_trailing_commas_but_keeps_urls() -> None:
    text = '{\n  // a comment\n  "url": "https://x.org/a", /* b */ "n": [1, 2,],\n}'
    assert jsonc.loads(text) == {"url": "https://x.org/a", "n": [1, 2]}


def test_formatters_are_found_in_language_blocks() -> None:
    settings = {"[json]": {"editor.defaultFormatter": "dprint.dprint"}}
    assert formatters(settings) == ["dprint.dprint"]


def test_matching_files_pass(tmp_path: Path) -> None:
    container = _container(["dprint.dprint", "rvben.rumdl"])
    assert _rules(tmp_path, **{".devcontainer/devcontainer.json": container}) == []


def test_a_formatter_not_recommended_is_reported(tmp_path: Path) -> None:
    extensions = '{ "recommendations": ["dprint.dprint"] }'
    assert _rules(tmp_path, **{".vscode/extensions.json": extensions}) == [
        SetupRule.FORMATTER_RECOMMENDED,
    ]


def test_a_recommendation_the_container_lacks_is_reported(tmp_path: Path) -> None:
    container = _container(["dprint.dprint"])
    assert _rules(tmp_path, **{".devcontainer/devcontainer.json": container}) == [
        SetupRule.DEVCONTAINER_EXTENSIONS,
    ]


def test_an_extension_only_the_container_has_is_reported(tmp_path: Path) -> None:
    container = _container(["dprint.dprint", "rvben.rumdl", "github.copilot"])
    assert _rules(tmp_path, **{".devcontainer/devcontainer.json": container}) == [
        SetupRule.DEVCONTAINER_EXTENSIONS,
    ]


def test_container_settings_are_reported(tmp_path: Path) -> None:
    container = _container(["dprint.dprint", "rvben.rumdl"], settings=True)
    assert _rules(tmp_path, **{".devcontainer/devcontainer.json": container}) == [
        SetupRule.DEVCONTAINER_SETTINGS,
    ]


def test_a_reasoned_comment_silences_a_container_only_extension(
    tmp_path: Path,
) -> None:
    container = _container(["dprint.dprint", "rvben.rumdl", "github.copilot"]).replace(
        '"github.copilot"',
        "// iglootools: ignore=devcontainer-extensions only Codespaces offers it\n"
        '        "github.copilot"',
    )
    assert _rules(tmp_path, **{".devcontainer/devcontainer.json": container}) == []
