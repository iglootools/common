import json
from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.projectsetup.check import check_project
from iglootools.projectsetup.rules import (
    SetupRule,
    bare_tools,
    read_project,
)

MISE = """\
[tools]
python = "3.15.2"
dprint = "0.65.0"
rumdl = "0.3.5"

[env]
UV_PYTHON = { value = "{{ tools.python.path }}", tools = true }
UV_PYTHON_DOWNLOADS = "never"
UV_PYTHON_PREFERENCE = "only-system"

[settings]
experimental = true
python.uv_venv_auto = "source"

[deps.uv]
auto = true

[tasks.install]
run = "mise deps install uv"

[tasks.reinstall]
run = "uv run --no-sync iglootools python reinstall"

[tasks.build-verify]
run = "uv run --no-sync iglootools python verify-version"

[tasks.lint]
run = [
  { task = "lint-fmt" },
  { task = "lint-ruff" },
  { task = "lint-markdown" },
  { task = "lint-types" },
  { task = "lint-boundaries" },
  { task = "lint-dead-code" },
  { task = "lint-lock" },
  { task = "lint-setup" },
  { task = "lint-shell" },
  { task = "lint-docs" },
  { task = "lint-python" },
  { task = "lint-commits" },
  { task = "lint-taskdocs" },
]

[tasks.lint-toolchain]
run = "uv run --no-sync iglootools preflight --tasks"

[tasks.lint-fmt]
run = [{ task = "lint-fmt-ruff" }, { task = "lint-fmt-dprint" }]

[tasks.fmt]
run = [{ task = "fmt-ruff" }, { task = "fmt-dprint" }, { task = "fmt-rumdl" }]

[tasks.lint-ruff]
depends = ["lint-toolchain"]
run = "uv run --no-sync ruff check ."

[tasks.lint-markdown]
depends = ["lint-toolchain"]
run = "rumdl check ."

[tasks.lint-types]
depends = ["lint-toolchain"]
run = "uv run --no-sync pyright"

[tasks.lint-boundaries]
depends = ["lint-toolchain"]
run = "uv run --no-sync lint-imports"

[tasks.lint-dead-code]
depends = ["lint-toolchain"]
run = "uv run --no-sync deadcode src tests"

[tasks.lint-lock]
run = [{ task = "lint-lock-uv" }]

[tasks.lint-lock-uv]
depends = ["lint-toolchain"]
run = "uv lock --check"

[tasks.lock]
run = [{ task = "lock-uv" }]

[tasks.lock-uv]
run = "uv run --no-sync iglootools repo lock-uv"

[tasks.lint-setup]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools repo lint-setup"

[tasks.lint-fmt-ruff]
depends = ["lint-toolchain"]
run = "uv run --no-sync ruff format --check ."

[tasks.lint-fmt-dprint]
depends = ["lint-toolchain"]
run = "dprint check"

[tasks.fmt-ruff]
depends = ["lint-toolchain"]
run = "uv run --no-sync ruff format ."

[tasks.fmt-dprint]
depends = ["lint-toolchain"]
run = "dprint fmt"

[tasks.fmt-rumdl]
depends = ["lint-toolchain"]
run = "rumdl fmt ."

[tasks.test-unit]
depends = ["lint-toolchain"]
run = "uv run --no-sync pytest tests/ -n auto"

[tasks.lint-python]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools python lint"

[tasks.lint-docs]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools docs lint"

[tasks.lint-commits]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools repo lint-commits"

[tasks.taskdocs]
run = "uv run --no-sync iglootools docs tasks"

[tasks.lint-taskdocs]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools docs tasks --check"

[tasks.lint-shell]
depends = ["lint-toolchain"]
run = "uv run --no-sync iglootools shell lint"

[tasks.test]
run = [{ task = "test-unit" }]

[tasks.preflight]
run = [{ tasks = ["lint", "test"] }]

[tasks.preflight-quick]
run = [{ tasks = ["lint", "test-unit"] }]
"""

PYPROJECT = """\
[project]
name = "demo"
requires-python = ">=3.14,<3.16"

[dependency-groups]
dev = [
  "pytest-xdist>=3.5.0,<4.0",
  "iglootools @ git+https://github.com/iglootools/common@v4.5.0",
]

[build-system]
requires = ["hatchling", "uv-dynamic-versioning"]
build-backend = "hatchling.build"

[tool.hatch.version]
source = "uv-dynamic-versioning"

[tool.uv-dynamic-versioning]
fallback-version = "0.0.0"

[tool.hatch.build.targets.wheel]
packages = ["src/demo"]

[tool.hatch.build.targets.sdist]
only-include = ["src/demo"]

[tool.hatch.build]
exclude = [".DS_Store"]

[tool.uv]
build-constraint-dependencies = ["hatchling==1.33.0"]
cache-keys = [{ file = "pyproject.toml" }, { git = { commit = true, tags = true } }]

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
venvPath = "."
venv = ".venv"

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


DEPENDABOT = """\
version: 2
updates:
  - package-ecosystem: "uv"
    directory: "/"
    schedule:
      interval: "weekly"
    open-pull-requests-limit: 0

  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "weekly"
    open-pull-requests-limit: 0 # security updates only
"""


def _project(tmp_path: Path, **files: str | None) -> list[SetupRule]:
    """Write a compliant Python project, with *files* replaced, and lint it."""
    contents: dict[str, str | None] = {
        "mise.toml": MISE,
        "pyproject.toml": PYPROJECT,
        ".gitignore": ".DS_Store\n.iglootools/\n.venv/\n",
        "renovate.json": json.dumps(RENOVATE),
        ".claude/settings.json": json.dumps(CLAUDE),
        "uv.lock": "version = 1\n",
        ".github/dependabot.yml": DEPENDABOT,
    }
    contents.update(files)
    for name, text in contents.items():
        if text is not None:
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(dedent(text), encoding="utf-8")
    for directory in ("src", "tests"):
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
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
                'depends = ["lint-toolchain"]\nrun = "uv run --no-sync pytest -n auto"',
            )
            + '\n[tasks.test-other]\ndepends = ["lint-toolchain"]\n'
            + 'run = "uv run --no-sync pytest other/ -n auto"\n'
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
            '{ task = "lint-shell" },',
            '{ task = "lint-shell" }, { task = "lint-links" },',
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
            '{ task = "lint-shell" },',
            '{ task = "lint-shell" }, { task = "lint-all-files" },',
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
        pyproject = (
            '[project]\nname = "site"\nrequires-python = ">=3.15"\n'
            "[dependency-groups]\n"
            'dev = ["iglootools @ git+https://github.com/iglootools/common@v4.5.0"]\n'
        )
        renovate = {"extends": ["github>iglootools/common//renovate/base#v4.5.0"]}
        assert (
            _project(
                tmp_path,
                **{
                    "pyproject.toml": pyproject,
                    "renovate.json": json.dumps(renovate),
                },
            )
            == []
        )

    def test_a_project_without_python_needs_no_pyright_lsp(
        self,
        tmp_path: Path,
    ) -> None:
        findings = _project(
            tmp_path,
            **{"pyproject.toml": None, ".claude/settings.json": "{}"},
        )
        assert SetupRule.CLAUDE_PLUGIN not in findings

    def test_a_project_that_builds_nothing_still_enables_pyright_lsp(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = '[project]\nname = "site"\nrequires-python = ">=3.15"\n'
        assert SetupRule.CLAUDE_PLUGIN in _project(
            tmp_path,
            **{"pyproject.toml": pyproject, ".claude/settings.json": "{}"},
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

    def test_a_project_without_pyright_lsp_is_reported(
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


class TestEnvironment:
    def test_uv_left_to_find_its_own_interpreter_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE.replace('UV_PYTHON_DOWNLOADS = "never"\n', "")
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.UV_INTERPRETER]

    def test_mise_creating_the_venv_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('uv_venv_auto = "source"', 'uv_venv_auto = "create|source"')
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.DEPS_UV]

    def test_an_install_running_uv_sync_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('"mise deps install uv"', '"uv sync"')
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.INSTALL_TASKS]

    def test_a_serial_pytest_task_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace("pytest tests/ -n auto", "pytest tests/")
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.PYTEST_XDIST]

    def test_an_unpinned_formatter_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('rumdl = "0.3.5"\n', "")
        assert _project(tmp_path, **{"mise.toml": mise}) == [SetupRule.FORMAT_TOOLS]

    def test_a_shell_script_needs_lint_shell(self, tmp_path: Path) -> None:
        mise = MISE.replace('  { task = "lint-shell" },\n', "").replace(
            "[tasks.lint-shell]",
            "[tasks.unused-shell]",
        )
        assert _project(
            tmp_path,
            **{"mise.toml": mise, "scripts/run.sh": "#!/bin/sh\n"},
        ) == [SetupRule.TASK_MISSING]

    def test_a_preflight_workflow_needs_ci_preflight(self, tmp_path: Path) -> None:
        assert _project(
            tmp_path,
            **{".github/workflows/preflight.yml": "name: preflight\n"},
        ) == [SetupRule.TASK_MISSING]

    def test_a_ci_preflight_that_skips_install_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE + '\n[tasks.ci-preflight]\nrun = [{ task = "preflight" }]\n'
        assert _project(
            tmp_path,
            **{"mise.toml": mise, ".github/workflows/preflight.yml": "name: x\n"},
        ) == [SetupRule.TASK_UNREACHED]

    def test_pyright_without_the_venv_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('venv = ".venv"\n', "")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYRIGHT_CONFIG,
        ]

    def test_a_version_not_from_git_is_reported_once_per_setting(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace(
            '[tool.uv-dynamic-versioning]\nfallback-version = "0.0.0"\n',
            "",
        )
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.VERSIONING,
        ]

    def test_one_comment_excuses_the_versioning(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            'requires = ["hatchling", "uv-dynamic-versioning"]',
            'requires = ["hatchling"]\n'
            "# iglootools: ignore=versioning the version is set by hand",
        ).replace('source = "uv-dynamic-versioning"', 'path = "VERSION"')
        mise = MISE.replace("[tasks.build-verify]", "[tasks.other-verify]")
        assert (
            _project(tmp_path, **{"pyproject.toml": pyproject, "mise.toml": mise}) == []
        )

    def test_a_package_hatchling_must_guess_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('exclude = [".DS_Store"]', "exclude = []")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PACKAGING,
        ]

    def test_code_running_git_needs_the_conftest_hook(self, tmp_path: Path) -> None:
        run_git = 'import subprocess\nsubprocess.run(["git", "status"], check=True)\n'
        assert _project(tmp_path, **{"src/demo/vcs.py": run_git}) == [
            SetupRule.GIT_ENVIRONMENT,
        ]
        hook = "def pytest_configure() -> None:\n    names('--local-env-vars')\n"
        other = tmp_path / "other"
        assert (
            _project(
                other,
                **{"src/demo/vcs.py": run_git, "tests/conftest.py": hook},
            )
            == []
        )

    def test_a_copied_security_policy_is_reported(self, tmp_path: Path) -> None:
        assert _project(tmp_path, **{".github/SECURITY.md": "# Security\n"}) == [
            SetupRule.COMMUNITY_FILE,
        ]

    def test_a_tracked_recording_is_reported(self, tmp_path: Path) -> None:
        gitignore = ".DS_Store\n.iglootools/\ndemo/demo.cast\ndemo/demo.gif\n"
        assert _project(
            tmp_path,
            **{"demo/session.cast": "{}\n", ".gitignore": gitignore},
        ) == [SetupRule.DEMO_CAST]

    def test_an_unpinned_iglootools_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace("common@v4.5.0", "common@main")
        assert _project(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.IGLOOTOOLS_PIN,
        ]


class TestDependabot:
    def test_a_uv_project_without_the_uv_entry_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        text = DEPENDABOT.replace('"uv"', '"npm"')
        assert _project(tmp_path, **{".github/dependabot.yml": text}) == [
            SetupRule.DEPENDABOT_UV,
        ]

    def test_a_uv_project_without_dependabot_yml_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert _project(tmp_path, **{".github/dependabot.yml": None}) == [
            SetupRule.DEPENDABOT_UV,
        ]

    def test_an_entry_allowing_version_updates_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        text = DEPENDABOT.replace(
            "open-pull-requests-limit: 0 # security updates only",
            "open-pull-requests-limit: 5",
        )
        assert _project(tmp_path, **{".github/dependabot.yml": text}) == [
            SetupRule.DEPENDABOT_VERSION_UPDATES,
        ]

    def test_an_entry_without_a_limit_is_reported(self, tmp_path: Path) -> None:
        text = DEPENDABOT.replace("    open-pull-requests-limit: 0\n\n", "\n", 1)
        assert _project(tmp_path, **{".github/dependabot.yml": text}) == [
            SetupRule.DEPENDABOT_VERSION_UPDATES,
        ]
