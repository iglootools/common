import json
import tomllib
from pathlib import Path

import pytest

from iglootools.standards.setup.check import check_project
from iglootools.standards.setup.findings import SetupRule
from iglootools.standards.setup.fixability import FIXED, MANUAL
from iglootools.standards.setup.fixing import plan_fixes, write_fixes
from iglootools.standards.setup.reading import ProjectSource, read_project
from iglootools.tools.claude import plugin
from tests.standards.setup.test_rules import (
    DEPENDABOT,
    GITIGNORE,
    MISE,
    PYPROJECT,
    SHELL_TASK,
    write_project,
)

EXTENSIONS = """\
{
  // what VSCode offers to install
  "recommendations": [
    "hverlin.mise-vscode",
    "tombi-toml.tombi", // TOML
    "charliermarsh.ruff",
    "astral-sh.ty",
  ],
}
"""

SETTINGS = """\
{
  "mise.configureExtensionsAutomatically": false,
  "python.languageServer": "None",
  "editor.formatOnSave": true,
  "[python]": { "editor.defaultFormatter": "charliermarsh.ruff" } // ruff's
}
"""

VSCODE = {
    ".vscode/extensions.json": EXTENSIONS,
    ".vscode/settings.json": SETTINGS,
    ".gitignore": GITIGNORE + ".vscode/mise-tools/\n",
}

DEVCONTAINER = """\
{
  "customizations": { "vscode": { "extensions": ["tombi-toml.tombi"] } }
}
"""

DPRINT = """\
{
  // why each is left alone
  "excludes": [],
  "plugins": [
    "npm:@dprint/json@0.28.3",
    "npm:@dprint/toml@0.11.3",
    "npm:@dprint/markdown@0.20.0",
    "npm:dprint-plugin-yaml@0.6.0",
    "npm:@dprint/dockerfile@0.11.0"
  ]
}
"""

RUMDL = """\
[global]
exclude = ["build/"]

[MD013]
reflow = true
code_blocks = true
"""

BROKEN: list[tuple[SetupRule, dict[str, str]]] = [
    (
        SetupRule.PYTHON_VERSION,
        {"pyproject.toml": PYPROJECT.replace("<3.16", "<3.15").replace("314", "313")},
    ),
    (SetupRule.TY_CONFIG, {"pyproject.toml": PYPROJECT.replace('"src", ', "")}),
    (
        SetupRule.TY_CONFIG,
        {"pyproject.toml": PYPROJECT.replace("[tool.ty.", "[tool.x.")},
    ),
    (
        SetupRule.PATCHING_BAN,
        {"pyproject.toml": PYPROJECT.replace('"unittest.mock".msg', '"x".msg')},
    ),
    (SetupRule.GITIGNORE_ENTRY, {".gitignore": "build/"}),
    (SetupRule.UV_INTERPRETER, {"mise.toml": MISE.replace("UV_PYTHON", "OTHER")}),
    (
        SetupRule.DEPS_UV,
        {
            "mise.toml": MISE.replace("experimental = true\n", "")
            .replace('python.uv_venv_auto = "source"', "")
            .replace("[deps.uv]\nauto = true\n", "")
            .replace('[hooks]\npostinstall = "mise deps install"\n', ""),
        },
    ),
    (
        SetupRule.PACKAGING,
        {"pyproject.toml": PYPROJECT.replace('exclude = [".DS_Store"]', "")},
    ),
    (SetupRule.DEMO_CAST, {"demo/demo.py": ""}),
    (
        SetupRule.RUFF_CONFIG,
        {
            "pyproject.toml": PYPROJECT.replace('select = ["ALL"]', 'select = ["E"]')
            .replace('"D203", ', "")
            .replace('extend-select = ["PLW1514"]', "")
            .replace("max-statements = 30", "")
            .replace('"tmp-refactoring/**" = ["INP001"]', ""),
        },
    ),
    (
        SetupRule.PYTEST_OPEN_RESOURCES,
        {"pyproject.toml": PYPROJECT.replace("[tool.pytest.ini_options]", "[x]")},
    ),
    (
        SetupRule.PYTEST_OPEN_RESOURCES,
        {"pyproject.toml": PYPROJECT.replace('  "error::ResourceWarning",\n', "")},
    ),
    (
        SetupRule.BOUNDARIES_CONFIG,
        {"pyproject.toml": PYPROJECT.replace("include_external_packages = true", "")},
    ),
    (
        SetupRule.RUMDL_CONFIG,
        {".rumdl.toml": RUMDL, "agents/a.md": "", "docs/cli-reference.md": ""},
    ),
    (SetupRule.MISE_LOCKFILE, {"mise.lock": ""}),
    (
        SetupRule.RELEASE_AGE,
        {
            "mise.toml": MISE.replace('minimum_release_age = "14d"', ""),
            "pyproject.toml": PYPROJECT.replace('"14 days"', '"7 days"'),
        },
    ),
    (
        SetupRule.FILE_TASK,
        {"mise-tasks/links": "#!/bin/sh\n# Check the links.\n\nlychee .\n"},
    ),
    (
        SetupRule.RENOVATE_TOOL,
        {
            "mise.toml": MISE.replace(
                '{ version = "44.0.0", allow_builds = ["re2"] }',
                '"44.0.0"',
            ),
        },
    ),
    (
        SetupRule.RENOVATE_TOOL,
        {"mise.toml": MISE.replace(', allow_builds = ["re2"]', "")},
    ),
    (
        SetupRule.RELEASE_AGE,
        {"pnpm-lock.yaml": "", "pnpm-workspace.yaml": "minimumReleaseAge: 10 # low\n"},
    ),
    (
        SetupRule.RENOVATE_PRESET,
        {"renovate.json": '{ "extends": ["github>iglootools/common//renovate/base"] }'},
    ),
    (SetupRule.CLAUDE_PLUGIN, {".claude/settings.json": "{}"}),
    (
        SetupRule.DEPENDABOT_UV,
        {".github/dependabot.yml": DEPENDABOT.replace('"uv"', '"npm"')},
    ),
    (
        SetupRule.DEPENDABOT_VERSION_UPDATES,
        {
            ".github/dependabot.yml": DEPENDABOT.replace(
                "    open-pull-requests-limit: 0\n",
                "",
            ).replace("limit: 0", "limit: 5"),
        },
    ),
    (
        SetupRule.FORMATTER_RECOMMENDED,
        {
            **VSCODE,
            ".vscode/settings.json": SETTINGS.replace(
                '"editor.formatOnSave": true,',
                '"editor.formatOnSave": true,'
                ' "[go]": { "editor.defaultFormatter": "golang.go" },',
            ),
        },
    ),
    (
        SetupRule.EXTENSION_RECOMMENDED,
        {
            **VSCODE,
            ".vscode/extensions.json": EXTENSIONS.replace(
                '    "hverlin.mise-vscode",\n',
                "",
            ),
        },
    ),
    (
        SetupRule.FORMAT_ON_SAVE,
        {
            **VSCODE,
            ".vscode/settings.json": SETTINGS.replace("true", "false").replace(
                '"charliermarsh.ruff"',
                '"ms-python.black-formatter"',
            ),
        },
    ),
    (
        SetupRule.TY_EXTENSION,
        {
            **VSCODE,
            ".vscode/extensions.json": EXTENSIONS.replace(
                "astral-sh.ty",
                "ms-python.vscode-pylance",
            ),
            ".vscode/settings.json": SETTINGS.replace('"None"', '"Pylance"'),
        },
    ),
    (
        SetupRule.TY_EXTENSION,
        {
            **VSCODE,
            ".vscode/extensions.json": EXTENSIONS.replace(
                '    "astral-sh.ty",\n',
                '    "ms-python.vscode-pylance",\n    "astral-sh.ty",\n',
            ),
        },
    ),
    (
        SetupRule.MISE_WRITES_SETTINGS,
        {
            **VSCODE,
            ".vscode/settings.json": SETTINGS.replace(
                '  "mise.configureExtensionsAutomatically": false,\n',
                "",
            ),
        },
    ),
    (
        SetupRule.DEVCONTAINER_EXTENSIONS,
        {**VSCODE, ".devcontainer/devcontainer.json": DEVCONTAINER},
    ),
    (
        SetupRule.DPRINT_CONFIG,
        {"dprint.json": DPRINT, ".mise/locks/a": "", "pnpm-lock.yaml": ""},
    ),
]
"""Projects breaking one rule in ways a fix covers."""


@pytest.mark.parametrize(("rule", "files"), BROKEN)
def test_a_fix_leaves_nothing_of_its_rule(
    tmp_path: Path,
    rule: SetupRule,
    files: dict[str, str],
) -> None:
    source = write_project(tmp_path, files, executable=False)
    broken = {finding.rule for finding in check_project(read_project(source))}
    assert rule in broken

    plan = plan_fixes(source)

    assert plan.left == ()
    assert {finding.rule for finding in plan.fixed} == broken


def test_a_wrong_formatter_is_replaced_not_recommended(tmp_path: Path) -> None:
    settings = SETTINGS.replace("charliermarsh.ruff", "ms-python.black-formatter")
    plan = plan_fixes(
        write_project(tmp_path, {**VSCODE, ".vscode/settings.json": settings}),
    )
    assert plan.files == {Path(".vscode/settings.json"): SETTINGS}


def test_a_dev_container_keeps_its_list_without_recommendations(tmp_path: Path) -> None:
    files = {".devcontainer/devcontainer.json": DEVCONTAINER}
    plan = plan_fixes(write_project(tmp_path, files))
    assert plan.changed == ()
    assert {f.rule for f in plan.left} == {SetupRule.DEVCONTAINER_EXTENSIONS}


def test_every_rule_is_either_fixed_or_left_for_a_reason() -> None:
    assert set(FIXED) | set(MANUAL) == set(SetupRule)
    assert not set(FIXED) & set(MANUAL)


def test_every_rule_said_to_be_fixed_is_fixed_in_a_test() -> None:
    assert {rule for rule, _ in BROKEN} == set(FIXED)


def test_a_silenced_finding_is_not_fixed(tmp_path: Path) -> None:
    pyproject = PYPROJECT.replace(
        "max-statements = 30",
        "max-statements = 50 # iglootools: ignore=ruff-config long parsers",
    )
    plan = plan_fixes(write_project(tmp_path, {"pyproject.toml": pyproject}))
    assert plan.changed == ()
    assert plan.fixed == ()


def test_a_finding_without_a_fix_is_left_and_the_rest_fixed(tmp_path: Path) -> None:
    mise = MISE + '\n[tasks.report]\nrun = "ruff check ."\n'
    plan = plan_fixes(
        write_project(tmp_path, {"mise.toml": mise, ".gitignore": ".venv/\n"}),
    )
    assert [finding.rule for finding in plan.left] == [SetupRule.BARE_TOOL]
    assert plan.changed == (Path(".gitignore"),)


def test_a_compliant_project_is_not_touched(tmp_path: Path) -> None:
    assert plan_fixes(write_project(tmp_path, {})).changed == ()


def test_writing_the_plan_changes_the_files_and_their_mode(tmp_path: Path) -> None:
    task = tmp_path / "mise-tasks" / "links"
    source = write_project(
        tmp_path,
        {
            "mise-tasks/links": SHELL_TASK.replace("set -euo pipefail\n", ""),
            ".gitignore": ".DS_Store",
        },
        executable=False,
    )
    plan = plan_fixes(source)
    assert not task.stat().st_mode & 0o111

    write_fixes(tmp_path, plan)

    assert task.stat().st_mode & 0o111
    assert task.read_text() == SHELL_TASK
    assert (tmp_path / ".gitignore").read_text() == GITIGNORE


PYRIGHT = """\
[project]
name = "demo"
requires-python = ">=3.14"

[build-system]
requires = ["hatchling"]

[dependency-groups]
dev = ["ruff>=0.17,<0.18"]

[tool.pyright]
include = ["src", "tests"]
"""


def test_a_project_on_pyright_moves_to_ty(tmp_path: Path) -> None:
    plan = plan_fixes(write_project(tmp_path, {"pyproject.toml": PYRIGHT}))
    tool = tomllib.loads(plan.files[Path("pyproject.toml")])["tool"]
    assert "pyright" not in tool
    assert tool["ty"]["src"] == {"include": ["src", "tests"]}
    assert SetupRule.TY_CONFIG not in {finding.rule for finding in plan.left}


def test_a_pyright_setting_ty_has_none_of_is_left_to_a_person(tmp_path: Path) -> None:
    pyproject = f"{PYRIGHT}reportMissingImports = false\n"
    plan = plan_fixes(write_project(tmp_path, {"pyproject.toml": pyproject}))
    assert SetupRule.TY_CONFIG in {finding.rule for finding in plan.left}
    text = plan.files.get(Path("pyproject.toml"), pyproject)
    assert "reportMissingImports = false" in text


def test_a_project_without_python_only_loses_pyright_s_plugin(tmp_path: Path) -> None:
    settings = {
        "enabledPlugins": {
            plugin.PLUGIN: True,
            "pyright-lsp@claude-plugins-official": True,
        },
        "extraKnownMarketplaces": {plugin.MARKETPLACE: plugin.MARKETPLACE_SOURCE},
    }
    (tmp_path / "mise.toml").write_text("[tools]\n", encoding="utf-8")
    (tmp_path / ".claude").mkdir()
    path = Path(".claude/settings.json")
    (tmp_path / path).write_text(json.dumps(settings), encoding="utf-8")
    plan = plan_fixes(ProjectSource(tmp_path, frozenset({"mise.toml"}), frozenset()))
    assert json.loads(plan.files[path])["enabledPlugins"] == {plugin.PLUGIN: True}
