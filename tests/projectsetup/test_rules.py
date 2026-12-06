import json
from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.projectsetup.rules import (
    SetupRule,
    bare_tools,
    check_project,
    read_project,
)

MISE = """\
[tools]
python = "3.15.2"

[tasks.lint]
run = [{ task = "lint-ruff" }, { task = "lint-lock-uv" }, { task = "lint-setup" }]

[tasks.lint-toolchain]
run = "uv run --no-sync iglootools preflight --tasks"

[tasks.lint-ruff]
depends = ["lint-toolchain"]
run = "uv run --no-sync ruff check ."

[tasks.lint-lock-uv]
depends = ["lint-toolchain"]
run = "uv lock --check"

[tasks.lint-setup]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools repo lint-setup"

[tasks.test]
run = [{ task = "test-unit" }]

[tasks.test-unit]
depends = ["lint-toolchain"]
run = "uv run --no-sync pytest tests/"

[tasks.preflight]
run = [{ tasks = ["lint", "test"] }]

[tasks.preflight-quick]
run = [{ tasks = ["lint", "test-unit"] }]
"""

PYPROJECT = """\
[project]
name = "demo"
requires-python = ">=3.14,<3.16"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.uv]
build-constraint-dependencies = ["hatchling==1.33.0"]

[tool.ruff]
target-version = "py314"

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"unittest.mock".msg = "Inject a fake."
"pytest.MonkeyPatch".msg = "Inject a fake."

[tool.pyright]
pythonVersion = "3.14"
include = ["src", "tests"]
typeCheckingMode = "strict"
reportUnnecessaryTypeIgnoreComment = "error"

[[tool.importlinter.contracts]]
name = "Layers"
type = "layers"
ignore_imports = [
  # The CLI wires everything.
  "demo.cli -> demo.core",
]
"""

RENOVATE = {
    "extends": [
        "config:recommended",
        "github>iglootools/common//renovate/base#v4.5.0",
        "github>iglootools/common//renovate/python#v4.5.0",
    ],
}

CLAUDE = {"enabledPlugins": {"pyright-lsp@claude-plugins-official": True}}


def _project(tmp_path: Path, **files: str | None) -> list[SetupRule]:
    """Write a compliant Python project, with *files* replaced, and lint it."""
    contents: dict[str, str | None] = {
        "mise.toml": MISE,
        "pyproject.toml": PYPROJECT,
        ".gitignore": ".DS_Store\n.iglootools/\n.venv/\n",
        "renovate.json": json.dumps(RENOVATE),
        ".claude/settings.json": json.dumps(CLAUDE),
        "uv.lock": "version = 1\n",
    }
    contents.update(files)
    for name, text in contents.items():
        if text is not None:
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(dedent(text), encoding="utf-8")
    for directory in ("src", "tests"):
        (tmp_path / directory).mkdir()
    tracked = [name for name, text in contents.items() if text is not None]
    return [finding.rule for finding in check_project(read_project(tmp_path, tracked))]


def test_a_compliant_project_has_no_findings(tmp_path: Path) -> None:
    assert _project(tmp_path) == []


class TestTasks:
    def test_a_lint_the_family_task_does_not_run_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE + (
            '\n[tasks.lint-extra]\ndepends = ["lint-toolchain"]\nrun = "dprint check"\n'
        )
        assert _project(tmp_path, **{"mise.toml": mise}) == [
            SetupRule.TASK_UNREACHED,
        ]

    def test_a_test_running_the_runner_itself_covers_every_suite(
        self,
        tmp_path: Path,
    ) -> None:
        mise = (
            MISE.replace(
                'run = [{ task = "test-unit" }]',
                'depends = ["lint-toolchain"]\nrun = "uv run --no-sync pytest tests/"',
            )
            + '\n[tasks.test-other]\ndepends = ["lint-toolchain"]\n'
            + 'run = "uv run --no-sync pytest other/"\n'
        )
        assert _project(tmp_path, **{"mise.toml": mise}) == []

    def test_a_missing_preflight_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace("[tasks.preflight-quick]", "[tasks.quick]")
        assert SetupRule.TASK_MISSING in _project(tmp_path, **{"mise.toml": mise})

    def test_a_preflight_that_skips_lint_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace(
            'run = [{ tasks = ["lint", "test"] }]',
            'run = [{ task = "test" }]',
        )
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.TASK_UNREACHED]

    def test_an_old_name_is_reported(self, tmp_path: Path) -> None:
        mise = MISE + '\n[tasks.format]\nrun = "dprint fmt"\n'
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.TASK_NAME]

    def test_two_commands_in_one_task_are_reported(self, tmp_path: Path) -> None:
        mise = MISE + '\n[tasks.docs]\nrun = ["echo a", "echo b"]\n'
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.MULTI_LINE_TASK]

    def test_a_bare_tool_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace("uv run --no-sync ruff check .", "ruff check .")
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.BARE_TOOL]

    def test_a_command_without_the_toolchain_check_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE.replace(
            'depends = ["lint-toolchain"]\nrun = "uv lock --check"',
            'run = "uv lock --check"',
        )
        assert _project(tmp_path, **{"mise.toml": mise}) == [
            SetupRule.TOOLCHAIN_DEPENDENCY,
        ]

    def test_a_file_task_without_the_toolchain_check_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE.replace(
            '{ task = "lint-setup" }]',
            '{ task = "lint-setup" }, { task = "lint-links" }]',
        )
        assert _project(
            tmp_path,
            **{"mise.toml": mise, "mise-tasks/lint-links": "#!/bin/sh\nlychee .\n"},
        ) == [SetupRule.TOOLCHAIN_DEPENDENCY]

    def test_an_unchecked_uv_lock_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('run = "uv lock --check"', 'run = "uv lock"')
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.LOCK_UV_TASK]

    def test_a_file_task_is_reached_through_mise_run(self, tmp_path: Path) -> None:
        mise = MISE.replace(
            '{ task = "lint-setup" }]',
            '{ task = "lint-setup" }, { task = "lint-all-files" }]',
        )
        assert (
            _project(
                tmp_path,
                **{
                    "mise.toml": mise,
                    "mise-tasks/lint-all-files": (
                        '#!/bin/sh\n#MISE depends=["lint-toolchain"]\n'
                        "mise run lint-links\n"
                    ),
                    "mise-tasks/lint-links": (
                        '#!/bin/sh\n#MISE depends=["lint-toolchain"]\nlychee .\n'
                    ),
                },
            )
            == []
        )


@pytest.mark.parametrize(
    ("command", "bare"),
    [
        ("ruff check .", ["ruff"]),
        ("uv run --no-sync ruff check .", []),
        ("FOO=1 pytest -x && uv run --no-sync pyright", ["pytest"]),
        ("dprint check", []),
    ],
)
def test_bare_tools_are_found_in_every_command(command: str, bare: list[str]) -> None:
    assert bare_tools(command, {"ruff", "pytest", "pyright"}) == bare


class TestPython:
    def test_a_python_version_out_of_step_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            'pythonVersion = "3.14"',
            'pythonVersion = "3.13"',
        )
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTHON_VERSION,
        ]

    def test_a_ceiling_past_the_latest_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(">=3.14,<3.16", ">=3.14,<3.17")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTHON_VERSION,
        ]

    def test_an_unpinned_build_backend_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('["hatchling==1.33.0"]', "[]")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.BUILD_CONSTRAINTS,
        ]

    def test_pyright_in_standard_mode_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('"strict"', '"standard"')
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYRIGHT_CONFIG,
        ]

    def test_pyright_leaving_out_the_tests_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('["src", "tests"]', '["src"]')
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYRIGHT_CONFIG,
        ]

    def test_a_patching_api_left_unbanned_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('"unittest.mock".msg = "Inject a fake."\n', "")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PATCHING_BAN,
        ]

    def test_an_ignored_import_without_its_reason_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace("  # The CLI wires everything.\n", "")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.IGNORE_IMPORTS_REASON,
        ]

    def test_a_comment_explains_the_group_under_it(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            '  "demo.cli -> demo.core",\n',
            '  "demo.cli -> demo.core",\n  "demo.cli -> demo.store",\n',
        )
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == []

    def test_a_project_that_builds_nothing_is_not_held_to_them(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = '[project]\nname = "site"\nrequires-python = ">=3.15"\n'
        renovate = {"extends": ["github>iglootools/common//renovate/base#v4.5.0"]}
        assert (
            _project(
                tmp_path,
                **{
                    "pyproject.toml": pyproject,
                    "renovate.json": json.dumps(renovate),
                    ".claude/settings.json": "{}",
                },
            )
            == []
        )


class TestRepositoryFiles:
    def test_a_missing_gitignore_entry_is_reported(self, tmp_path: Path) -> None:
        assert _project(tmp_path, **{".gitignore": ".DS_Store\n"}) == [
            SetupRule.GITIGNORE_ENTRY,
        ]

    def test_an_unpinned_preset_is_reported(self, tmp_path: Path) -> None:
        renovate = {
            "extends": [
                "github>iglootools/common//renovate/base",
                "github>iglootools/common//renovate/python#v4.5.0",
            ],
        }
        assert _project(tmp_path, **{"renovate.json": json.dumps(renovate)}) == [
            SetupRule.RENOVATE_PRESET,
        ]

    def test_common_extends_its_own_presets_unpinned(self, tmp_path: Path) -> None:
        renovate = {
            "extends": [
                "github>iglootools/common//renovate/base",
                "github>iglootools/common//renovate/python",
            ],
        }
        pyproject = PYPROJECT.replace('name = "demo"', 'name = "iglootools"')
        assert (
            _project(
                tmp_path,
                **{"renovate.json": json.dumps(renovate), "pyproject.toml": pyproject},
            )
            == []
        )

    def test_a_python_project_without_pyright_lsp_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert _project(tmp_path, **{".claude/settings.json": "{}"}) == [
            SetupRule.CLAUDE_PLUGIN,
        ]


class TestIgnoreComments:
    def test_a_comment_with_a_reason_silences_its_finding(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE.replace(
            'run = "uv run --no-sync ruff check ."',
            "# iglootools: ignore=bare-tool ruff comes from the system here\n"
            'run = "ruff check ."',
        )
        assert _project(tmp_path, **{"mise.toml": mise}) == []

    def test_a_comment_without_a_reason_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace(
            'run = "uv run --no-sync ruff check ."',
            '# iglootools: ignore=bare-tool\nrun = "ruff check ."',
        )
        assert sorted(_project(tmp_path, **{"mise.toml": mise})) == sorted(
            [SetupRule.BARE_TOOL, SetupRule.INVALID_IGNORE],
        )
