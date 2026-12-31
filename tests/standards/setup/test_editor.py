import json
from pathlib import Path

from iglootools.foundation import jsonc
from iglootools.standards.setup.check import check_project
from iglootools.standards.setup.extensionedit import recommendations, with_extensions
from iglootools.standards.setup.findings import SetupRule
from iglootools.standards.setup.reading import ProjectSource, read_project
from iglootools.standards.setup.rules.editor import formatters

EXTENSIONS = (
    "{\n  // what VSCode offers to install\n"
    '  "recommendations": ["dprint.dprint", "rvben.rumdl",],\n}\n'
)
SETTINGS = (
    '{\n  "mise.configureExtensionsAutomatically": false,\n'
    '  "[json]": { "editor.defaultFormatter": "dprint.dprint" },\n'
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
        "mise.toml": "[tools]\nnode = '24'\n",
        **files,
    }
    for name, text in contents.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    project = read_project(ProjectSource(tmp_path, frozenset(contents)))
    editor_rules = {
        SetupRule.FORMATTER_RECOMMENDED,
        SetupRule.DEVCONTAINER_EXTENSIONS,
        SetupRule.DEVCONTAINER_SETTINGS,
        SetupRule.INVALID_IGNORE,
        SetupRule.MISE_WRITES_SETTINGS,
        SetupRule.TY_EXTENSION,
    }
    return [f.rule for f in check_project(project) if f.rule in editor_rules]


PYPROJECT = '[project]\nname = "demo"\n\n[build-system]\nrequires = ["hatchling"]\n'
TY_EXTENSIONS = (
    '{ "recommendations": ["dprint.dprint", "rvben.rumdl", "astral-sh.ty"] }'
)
TY_SETTINGS = SETTINGS.replace("{\n", '{\n  "python.languageServer": "None",\n', 1)


class TestTypeChecker:
    def test_a_python_project_set_up_for_ty_passes(self, tmp_path: Path) -> None:
        files = {
            "pyproject.toml": PYPROJECT,
            ".vscode/extensions.json": TY_EXTENSIONS,
            ".vscode/settings.json": TY_SETTINGS,
        }
        assert _rules(tmp_path, **files) == []

    def test_a_python_project_without_ty_s_extension_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        files = {"pyproject.toml": PYPROJECT, ".vscode/settings.json": TY_SETTINGS}
        assert _rules(tmp_path, **files) == [SetupRule.TY_EXTENSION]

    def test_pylance_recommended_alongside_ty_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        extensions = TY_EXTENSIONS.replace(
            '"astral-sh.ty"',
            '"astral-sh.ty", "ms-python.vscode-pylance"',
        )
        files = {
            "pyproject.toml": PYPROJECT,
            ".vscode/extensions.json": extensions,
            ".vscode/settings.json": TY_SETTINGS,
        }
        assert _rules(tmp_path, **files) == [SetupRule.TY_EXTENSION]

    def test_the_python_language_server_left_on_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        files = {"pyproject.toml": PYPROJECT, ".vscode/extensions.json": TY_EXTENSIONS}
        assert _rules(tmp_path, **files) == [SetupRule.TY_EXTENSION]

    def test_a_project_that_builds_no_package_needs_no_ty(
        self,
        tmp_path: Path,
    ) -> None:
        assert _rules(tmp_path) == []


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


ALBERTA_BEFORE = """\
{
  "customizations": {
    "vscode": {
      "extensions": [
        // mise's tasks and tools
        "hverlin.mise-vscode"
      ]
    }
  }
}
"""


def test_missing_recommendations_are_appended_with_comments_kept() -> None:
    rewritten = with_extensions(ALBERTA_BEFORE, ["hverlin.mise-vscode", "rvben.rumdl"])
    assert rewritten == ALBERTA_BEFORE.replace(
        '"hverlin.mise-vscode"\n',
        '"hverlin.mise-vscode",\n        "rvben.rumdl"\n',
    )


def test_a_trailing_comma_style_is_kept() -> None:
    container = ALBERTA_BEFORE.replace('mise-vscode"', 'mise-vscode",')
    rewritten = with_extensions(container, ["hverlin.mise-vscode", "rvben.rumdl"])
    assert rewritten is not None
    assert '"rvben.rumdl",\n      ]' in rewritten


def test_an_extension_nobody_recommends_is_removed_with_its_comments() -> None:
    rewritten = with_extensions(ALBERTA_BEFORE, ["rvben.rumdl"])
    assert rewritten is not None
    assert "mise" not in rewritten
    assert jsonc.loads(rewritten) == {
        "customizations": {"vscode": {"extensions": ["rvben.rumdl"]}},
    }


def test_a_silenced_extension_is_kept() -> None:
    container = ALBERTA_BEFORE.replace(
        "// mise's tasks and tools",
        "// iglootools: ignore=devcontainer-extensions only the container runs mise",
    )
    rewritten = with_extensions(container, ["rvben.rumdl"])
    assert rewritten is not None
    assert jsonc.loads(rewritten) == {
        "customizations": {
            "vscode": {"extensions": ["hverlin.mise-vscode", "rvben.rumdl"]},
        },
    }


def test_a_right_list_is_left_alone() -> None:
    assert with_extensions(ALBERTA_BEFORE, ["HVERLIN.mise-vscode"]) is None


def test_an_inline_list_is_rewritten_inline() -> None:
    container = _container(["dprint.dprint", "other.ext"]).replace(
        '[\n        "dprint.dprint",\n        "other.ext"\n      ]',
        '["dprint.dprint", "other.ext"]',
    )
    assert '["dprint.dprint", "other.ext"]' in container
    rewritten = with_extensions(container, ["dprint.dprint", "rvben.rumdl"])
    assert rewritten is not None
    assert '["dprint.dprint", "rvben.rumdl"]' in rewritten


def test_a_bracket_in_a_comment_or_string_does_not_end_the_list() -> None:
    container = ALBERTA_BEFORE.replace(
        "// mise's tasks and tools",
        "// tasks ] and [ tools",
    )
    rewritten = with_extensions(container, ["hverlin.mise-vscode", "rvben.rumdl"])
    assert rewritten is not None
    assert jsonc.loads(rewritten) == {
        "customizations": {
            "vscode": {"extensions": ["hverlin.mise-vscode", "rvben.rumdl"]},
        },
    }


def test_a_container_without_a_list_is_left_to_a_person() -> None:
    assert with_extensions('{\n  "name": "x"\n}\n', ["rvben.rumdl"]) is None


def test_recommendations_are_read_from_jsonc() -> None:
    assert recommendations(EXTENSIONS) == ["dprint.dprint", "rvben.rumdl"]
    assert recommendations("{ not json") == []


def test_settings_letting_mise_vscode_write_them_are_reported(tmp_path: Path) -> None:
    settings = SETTINGS.replace("false", "true")
    assert _rules(tmp_path, **{".vscode/settings.json": settings}) == [
        SetupRule.MISE_WRITES_SETTINGS,
    ]


def test_settings_silent_on_mise_vscode_are_reported(tmp_path: Path) -> None:
    line = '  "mise.configureExtensionsAutomatically": false,\n'
    settings = SETTINGS.replace(line, "")
    assert _rules(tmp_path, **{".vscode/settings.json": settings}) == [
        SetupRule.MISE_WRITES_SETTINGS,
    ]


def _findings(tmp_path: Path, rule: SetupRule, **files: str) -> list[str]:
    """Lint *files* alone, and return the subject of each *rule* finding."""
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    project = read_project(ProjectSource(tmp_path, frozenset(files)))
    return [f.subject for f in check_project(project) if f.rule == rule]


def test_an_extension_a_tool_needs_unrecommended_is_reported(tmp_path: Path) -> None:
    assert _findings(
        tmp_path,
        SetupRule.EXTENSION_RECOMMENDED,
        **{
            ".vscode/extensions.json": EXTENSIONS,
            "mise.toml": "[tools]\nnode = '24'\n",
            "dprint.json": "{}",
        },
    ) == ["hverlin.mise-vscode", "tombi-toml.tombi"]


def test_every_extension_the_tools_need_recommended_passes(tmp_path: Path) -> None:
    extensions = json.dumps(
        {"recommendations": ["hverlin.mise-vscode", "tombi-toml.tombi"]},
    )
    assert (
        _findings(
            tmp_path,
            SetupRule.EXTENSION_RECOMMENDED,
            **{".vscode/extensions.json": extensions, "mise.toml": "[tools]\n"},
        )
        == []
    )


def test_a_language_not_formatted_on_save_by_its_task_is_reported(
    tmp_path: Path,
) -> None:
    settings = json.dumps(
        {
            "[json]": {"editor.defaultFormatter": "dprint.dprint"},
            "[jsonc]": {"editor.defaultFormatter": "dprint.dprint"},
            "[toml]": {"editor.defaultFormatter": "tombi-toml.tombi"},
            "[yaml]": {"editor.defaultFormatter": "dprint.dprint"},
            "[markdown]": {
                "editor.defaultFormatter": "rvben.rumdl",
                "editor.formatOnSave": False,
            },
            "editor.formatOnSave": True,
        },
    )
    assert _findings(
        tmp_path,
        SetupRule.FORMAT_ON_SAVE,
        **{
            ".vscode/settings.json": settings,
            "dprint.json": "{}",
            ".rumdl.toml": "",
        },
    ) == ["[toml] editor.defaultFormatter", "[markdown] editor.formatOnSave"]


def test_format_on_save_turned_on_per_language_passes(tmp_path: Path) -> None:
    settings = json.dumps(
        {
            "[markdown]": {
                "editor.defaultFormatter": "rvben.rumdl",
                "editor.formatOnSave": True,
            },
        },
    )
    assert (
        _findings(
            tmp_path,
            SetupRule.FORMAT_ON_SAVE,
            **{".vscode/settings.json": settings, ".rumdl.toml": ""},
        )
        == []
    )
