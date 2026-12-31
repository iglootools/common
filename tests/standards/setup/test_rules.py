import json
from collections.abc import Mapping
from pathlib import Path
from textwrap import dedent
from typing import ClassVar

import pytest

from iglootools.standards.setup.check import check_project
from iglootools.standards.setup.findings import SetupRule
from iglootools.standards.setup.reading import ProjectSource, read_project
from iglootools.standards.setup.rules.tasks import bare_tools

MISE = """\
[tools]
python = "3.15.2"
dprint = "0.65.0"
rumdl = "0.3.5"
"npm:renovate" = { version = "44.0.0", allow_builds = ["re2"] }

[env]
UV_PYTHON = { value = "{{ tools.python.path }}", tools = true }
UV_PYTHON_DOWNLOADS = "never"
UV_PYTHON_PREFERENCE = "only-system"

[settings]
experimental = true
python.uv_venv_auto = "source"
minimum_release_age = "14d"

[deps.uv]
auto = true

[hooks]
postinstall = "mise deps install"

[tasks.install]
run = "mise deps install uv"

[tasks.test-slow]
run = "uv run --no-sync pytest slow/ -n auto"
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
exclude-newer = "14 days"
build-constraint-dependencies = ["hatchling==1.33.0"]
cache-keys = [{ file = "pyproject.toml" }, { git = { commit = true, tags = true } }]

[tool.ruff]
target-version = "py314"

[tool.ruff.lint]
preview = true
explicit-preview-rules = true
select = ["ALL"]
extend-select = ["PLW1514"]
ignore = [
  "D203", "D212", "CPY001", "TC001", "TC002", "TC003", "RET505", "RET506", "RET507",
  "RET508", "C901", "PLR0911", "PLR0912", "PLR0913", "S603", "S607",
]

[tool.ruff.lint.per-file-ignores]
"tmp-refactoring/**" = ["INP001"]

[tool.ruff.lint.flake8-tidy-imports]
ban-relative-imports = "all"

[tool.ruff.lint.pylint]
max-statements = 30

[tool.ruff.lint.isort]
combine-as-imports = true

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"unittest.mock".msg = "Inject a fake."
"pytest.MonkeyPatch".msg = "Inject a fake."

[tool.pytest.ini_options]
filterwarnings = [
  "error::ResourceWarning",
  "error::pytest.PytestUnraisableExceptionWarning",
]

[tool.ty.environment]
python = ".venv"

[tool.ty.src]
include = ["src", "tests"]

[tool.ty.rules]
all = "error"

[tool.ty.analysis]
respect-type-ignore-comments = false

[tool.ty.terminal]
error-on-warning = true

[tool.importlinter]
root_package = "demo"
include_external_packages = true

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

GITIGNORE = """\
.DS_Store
.iglootools/
.claude/worktrees/
.claude/settings.local.json
mise.local.toml
.venv/
__pycache__/
"""

CLAUDE = {"enabledPlugins": {"ty-lsp@iglootools-plugins": True}}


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

CONFTEST = """\
@pytest.fixture
def monkeypatch() -> NoReturn:
    pytest.fail("tests do not patch")
"""

SHELL_TASK = "#!/usr/bin/env bash\nset -euo pipefail\n\nlychee .\n"


def lint_files(tmp_path: Path, **files: str | None) -> list[SetupRule]:
    """Write a compliant Python project, with *files* replaced, and lint it."""
    return lint_project_files(tmp_path, files)


def lint_project_files(
    tmp_path: Path,
    files: Mapping[str, str | None],
    *,
    executable: bool = True,
) -> list[SetupRule]:
    """
    Write a compliant Python project, with *files* replaced, and lint it.

    Its file tasks are tracked as executable unless *executable* is false.
    """
    project = read_project(write_project(tmp_path, files, executable=executable))
    return [finding.rule for finding in check_project(project)]


def write_project(
    tmp_path: Path,
    files: Mapping[str, str | None],
    *,
    executable: bool = True,
) -> ProjectSource:
    """
    Write a compliant Python project, with *files* replaced, None for a file it lacks.

    Its file tasks are tracked as executable unless *executable* is false.
    """
    contents: dict[str, str | None] = {
        "mise.toml": MISE,
        "pyproject.toml": PYPROJECT,
        ".gitignore": GITIGNORE,
        "renovate.json": json.dumps(RENOVATE),
        ".claude/settings.json": json.dumps(CLAUDE),
        "uv.lock": "version = 1\n",
        ".github/dependabot.yml": DEPENDABOT,
        "tests/conftest.py": CONFTEST,
        "build-constraints.txt": "hatchling==1.33.0\n",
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
    executables = [
        name for name in tracked if executable and name.startswith("mise-tasks/")
    ]
    return ProjectSource(tmp_path, frozenset(tracked), frozenset(executables))


def test_a_compliant_project_has_no_findings(tmp_path: Path) -> None:
    assert lint_files(tmp_path) == []


class TestTasks:
    def test_no_task_is_asked_for_by_name(self, tmp_path: Path) -> None:
        mise = MISE.split("[tasks.install]", maxsplit=1)[0]
        assert lint_files(tmp_path, **{"mise.toml": mise}) == []

    def test_two_commands_in_one_task_are_reported(self, tmp_path: Path) -> None:
        mise = MISE + '\n[tasks.docs]\nrun = ["echo a", "echo b"]\n'
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [
            SetupRule.MULTI_LINE_TASK,
        ]

    def test_a_bare_tool_is_reported(self, tmp_path: Path) -> None:
        mise = MISE + '\n[tasks.report]\nrun = "ruff check ."\n'
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.BARE_TOOL]


@pytest.mark.parametrize(
    ("command", "bare"),
    [
        ("ruff check .", ["ruff"]),
        ("uv run --no-sync ruff check .", []),
        ("FOO=1 pytest -x && uv run --no-sync ty check", ["pytest"]),
        ("dprint check", []),
    ],
)
def test_bare_tools_are_found_in_every_command(command: str, bare: list[str]) -> None:
    assert bare_tools(command, {"ruff", "pytest", "ty"}) == bare


PUBLISHING = """\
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
"""

CACHE_KEYS = (
    'cache-keys = [{ file = "pyproject.toml" }, { git = { commit = true, tags = true'
    " } }]\n"
)

WORKSPACE = """\
[tool.uv.workspace]
members = ["tools/*"]
"""


class TestWorkspaceOfUnpublishedPackages:
    """A project that is no package, with one in its uv workspace."""

    files: ClassVar[dict[str, str | None]] = {
        "pyproject.toml": PYPROJECT.replace(PUBLISHING, WORKSPACE).replace(
            CACHE_KEYS,
            "",
        ),
        "build-constraints.txt": None,
    }

    def _lint(self, tmp_path: Path, old: str, new: str) -> list[SetupRule]:
        pyproject = self.files["pyproject.toml"] or ""
        assert old in pyproject
        files = {**self.files, "pyproject.toml": pyproject.replace(old, new)}
        return lint_project_files(tmp_path, files)

    def test_no_publishing_rule_applies(self, tmp_path: Path) -> None:
        assert lint_project_files(tmp_path, self.files) == []

    @pytest.mark.parametrize(
        ("old", "new", "rule"),
        [
            ('all = "error"', 'all = "warn"', SetupRule.TY_CONFIG),
            ('select = ["ALL"]', "select = []", SetupRule.RUFF_CONFIG),
            ('["hatchling==1.33.0"]', "[]", SetupRule.BUILD_CONSTRAINTS),
            ('"pytest-xdist>=3.5.0,<4.0",', "", SetupRule.PYTEST_XDIST),
        ],
    )
    def test_the_rules_for_python_code_apply(
        self,
        tmp_path: Path,
        old: str,
        new: str,
        rule: SetupRule,
    ) -> None:
        assert self._lint(tmp_path, old, new) == [rule]


class TestPython:
    def test_build_constraints_without_their_hashes_are_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_files(tmp_path, **{"build-constraints.txt": None}) == [
            SetupRule.BUILD_HASHES,
        ]

    def test_a_python_version_out_of_step_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            'python = ".venv"',
            'python = ".venv"\npython-version = "3.13"',
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTHON_VERSION,
        ]

    def test_ty_s_version_matching_the_floor_passes(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            'python = ".venv"',
            'python = ".venv"\npython-version = "3.14"',
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == []

    def test_a_ceiling_past_the_latest_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(">=3.14,<3.16", ">=3.14,<3.17")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTHON_VERSION,
        ]

    def test_an_unpinned_build_backend_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('["hatchling==1.33.0"]', "[]")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.BUILD_CONSTRAINTS,
        ]

    def test_ty_with_rules_left_at_their_default_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace('all = "error"', 'all = "warn"')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.TY_CONFIG,
        ]

    def test_ty_honouring_type_ignore_comments_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace("respect-type-ignore-comments = false\n", "")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.TY_CONFIG,
        ]

    def test_ty_leaving_out_the_tests_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('["src", "tests"]', '["src"]')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.TY_CONFIG,
        ]

    def test_a_leftover_pyright_table_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT + '\n[tool.pyright]\ntypeCheckingMode = "strict"\n'
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.TY_CONFIG,
        ]

    def test_a_patching_api_left_unbanned_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('"unittest.mock".msg = "Inject a fake."\n', "")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PATCHING_BAN,
        ]

    def test_an_ignored_import_without_its_reason_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace("  # The CLI wires everything.\n", "")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.IGNORE_IMPORTS_REASON,
        ]

    def test_a_comment_explains_the_group_under_it(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            '  "demo.cli -> demo.core",\n',
            '  "demo.cli -> demo.core",\n  "demo.cli -> demo.store",\n',
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == []

    def test_a_project_that_builds_nothing_is_not_held_to_them(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = (
            '[project]\nname = "site"\nrequires-python = ">=3.15"\n'
            "[dependency-groups]\n"
            'dev = ["iglootools @ git+https://github.com/iglootools/common@v4.5.0"]\n'
            '[tool.uv]\nexclude-newer = "14 days"\n'
        )
        renovate = {"extends": ["github>iglootools/common//renovate/base#v4.5.0"]}
        assert (
            lint_files(
                tmp_path,
                **{
                    "pyproject.toml": pyproject,
                    "mise.toml": MISE.replace("[tasks.test-slow]", "[tasks.slow]"),
                    "renovate.json": json.dumps(renovate),
                },
            )
            == []
        )

    def test_a_project_without_python_needs_no_ty_lsp(
        self,
        tmp_path: Path,
    ) -> None:
        findings = lint_files(
            tmp_path,
            **{
                "pyproject.toml": None,
                ".claude/settings.json": "{}",
                "tests/conftest.py": None,
            },
        )
        assert SetupRule.CLAUDE_PLUGIN not in findings

    def test_a_project_that_builds_nothing_still_enables_ty_lsp(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = '[project]\nname = "site"\nrequires-python = ">=3.15"\n'
        assert SetupRule.CLAUDE_PLUGIN in lint_files(
            tmp_path,
            **{"pyproject.toml": pyproject, ".claude/settings.json": "{}"},
        )


class TestRepositoryFiles:
    def test_committed_vscode_settings_need_mise_tools_ignored(
        self,
        tmp_path: Path,
    ) -> None:
        settings = {".vscode/settings.json": "{}"}
        assert SetupRule.GITIGNORE_ENTRY in lint_files(tmp_path, **settings)
        assert SetupRule.GITIGNORE_ENTRY not in lint_files(
            tmp_path / "ignored",
            **settings,
            **{".gitignore": GITIGNORE + ".vscode/mise-tools/\n"},
        )

    @pytest.mark.parametrize("entry", GITIGNORE.splitlines())
    def test_a_missing_gitignore_entry_is_reported(
        self,
        tmp_path: Path,
        entry: str,
    ) -> None:
        gitignore = GITIGNORE.replace(f"{entry}\n", "")
        source = write_project(tmp_path, {".gitignore": gitignore})
        assert [
            (found.rule, found.subject) for found in check_project(read_project(source))
        ] == [
            (SetupRule.GITIGNORE_ENTRY, entry),
        ]

    def test_only_a_python_project_has_to_ignore_bytecode(self, tmp_path: Path) -> None:
        assert SetupRule.GITIGNORE_ENTRY not in lint_files(
            tmp_path,
            **{
                "pyproject.toml": '[project]\nname = "site"\n',
                ".gitignore": GITIGNORE.replace("__pycache__/\n", ""),
            },
        )

    def test_an_unpinned_preset_is_reported(self, tmp_path: Path) -> None:
        renovate = {
            "extends": [
                "github>iglootools/common//renovate/base",
                "github>iglootools/common//renovate/python#v4.5.0",
            ],
        }
        assert lint_files(tmp_path, **{"renovate.json": json.dumps(renovate)}) == [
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
            lint_files(
                tmp_path,
                **{"renovate.json": json.dumps(renovate), "pyproject.toml": pyproject},
            )
            == []
        )

    def test_a_project_without_ty_lsp_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_files(tmp_path, **{".claude/settings.json": "{}"}) == [
            SetupRule.CLAUDE_PLUGIN,
        ]

    def test_a_project_still_enabling_pyright_lsp_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        settings = {
            "enabledPlugins": {
                "ty-lsp@iglootools-plugins": True,
                "pyright-lsp@claude-plugins-official": True,
            },
        }
        assert lint_files(
            tmp_path,
            **{".claude/settings.json": json.dumps(settings)},
        ) == [SetupRule.CLAUDE_PLUGIN]


class TestIgnoreComments:
    def test_a_comment_with_a_reason_silences_its_finding(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE + (
            "\n[tasks.report]\n"
            "# iglootools: ignore=bare-tool ruff comes from the system here\n"
            'run = "ruff check ."\n'
        )
        assert lint_files(tmp_path, **{"mise.toml": mise}) == []

    def test_a_comment_without_a_reason_is_reported(self, tmp_path: Path) -> None:
        mise = (
            MISE
            + '\n[tasks.report]\n# iglootools: ignore=bare-tool\nrun = "ruff check ."\n'
        )
        assert sorted(lint_files(tmp_path, **{"mise.toml": mise})) == sorted(
            [SetupRule.BARE_TOOL, SetupRule.INVALID_IGNORE],
        )


class TestEnvironment:
    def test_uv_left_to_find_its_own_interpreter_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        mise = MISE.replace('UV_PYTHON_DOWNLOADS = "never"\n', "")
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.UV_INTERPRETER]

    def test_mise_creating_the_venv_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('uv_venv_auto = "source"', 'uv_venv_auto = "create|source"')
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.DEPS_UV]

    def test_an_install_that_leaves_no_venv_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('postinstall = "mise deps install"', 'postinstall = "true"')
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.DEPS_UV]

    def test_a_postinstall_list_running_the_deps_passes(self, tmp_path: Path) -> None:
        mise = MISE.replace(
            'postinstall = "mise deps install"',
            'postinstall = ["echo hi", { run = "mise deps install" }]',
        )
        assert lint_files(tmp_path, **{"mise.toml": mise}) == []

    def test_an_install_running_uv_sync_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('"mise deps install uv"', '"uv sync"')
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.INSTALL_TASKS]

    def test_a_serial_pytest_task_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace("pytest slow/ -n auto", "pytest slow/")
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.PYTEST_XDIST]

    def test_an_unpinned_formatter_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('rumdl = "0.3.5"\n', "")
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.FORMAT_TOOLS]

    def test_ty_without_the_venv_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('python = ".venv"\n', "")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.TY_CONFIG,
        ]

    def test_a_version_not_from_git_is_reported_once_per_setting(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace(
            '[tool.uv-dynamic-versioning]\nfallback-version = "0.0.0"\n',
            "",
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.VERSIONING,
        ]

    def test_one_comment_excuses_the_versioning(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            'requires = ["hatchling", "uv-dynamic-versioning"]',
            'requires = ["hatchling"]\n'
            "# iglootools: ignore=versioning the version is set by hand",
        ).replace('source = "uv-dynamic-versioning"', 'path = "VERSION"')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == []

    def test_a_package_hatchling_must_guess_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('exclude = [".DS_Store"]', "exclude = []")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PACKAGING,
        ]

    def test_code_running_git_needs_the_conftest_hook(self, tmp_path: Path) -> None:
        run_git = 'import subprocess\nsubprocess.run(["git", "status"], check=True)\n'
        assert lint_files(tmp_path, **{"src/demo/vcs.py": run_git}) == [
            SetupRule.GIT_ENVIRONMENT,
        ]
        hook = (
            CONFTEST
            + "def pytest_configure() -> None:\n    names('--local-env-vars')\n"
        )
        other = tmp_path / "other"
        assert (
            lint_files(
                other,
                **{"src/demo/vcs.py": run_git, "tests/conftest.py": hook},
            )
            == []
        )

    def test_a_refactoring_script_needs_no_git_hook(
        self,
        tmp_path: Path,
    ) -> None:
        run_git = (
            'import subprocess\nsubprocess.run(["git", "mv", "a", "b"], check=True)\n'
        )
        assert lint_files(tmp_path, **{"tmp-refactoring/rename.py": run_git}) == []

    def test_a_copied_security_policy_is_reported(self, tmp_path: Path) -> None:
        assert lint_files(tmp_path, **{".github/SECURITY.md": "# Security\n"}) == [
            SetupRule.COMMUNITY_FILE,
        ]

    def test_a_tracked_recording_is_reported(self, tmp_path: Path) -> None:
        gitignore = GITIGNORE + "demo/demo.cast\ndemo/demo.gif\n"
        assert lint_files(
            tmp_path,
            **{"demo/session.cast": "{}\n", ".gitignore": gitignore},
        ) == [SetupRule.DEMO_CAST]

    def test_an_unpinned_iglootools_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace("common@v4.5.0", "common@main")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.IGLOOTOOLS_PIN,
        ]


class TestDependabot:
    def test_a_uv_project_without_the_uv_entry_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        text = DEPENDABOT.replace('"uv"', '"npm"')
        assert lint_files(tmp_path, **{".github/dependabot.yml": text}) == [
            SetupRule.DEPENDABOT_UV,
        ]

    def test_a_uv_project_without_dependabot_yml_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_files(tmp_path, **{".github/dependabot.yml": None}) == [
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
        assert lint_files(tmp_path, **{".github/dependabot.yml": text}) == [
            SetupRule.DEPENDABOT_VERSION_UPDATES,
        ]

    def test_an_entry_without_a_limit_is_reported(self, tmp_path: Path) -> None:
        text = DEPENDABOT.replace("    open-pull-requests-limit: 0\n\n", "\n", 1)
        assert lint_files(tmp_path, **{".github/dependabot.yml": text}) == [
            SetupRule.DEPENDABOT_VERSION_UPDATES,
        ]
