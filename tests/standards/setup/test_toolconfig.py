import json
import tomllib
from pathlib import Path

from iglootools.standards.setup.findings import SetupRule
from iglootools.standards.setup.rules.ruff import ADR_003_IGNORES
from tests.standards.setup.test_rules import (
    MISE,
    PYPROJECT,
    SHELL_TASK,
    lint_files,
    lint_project_files,
)

ROOT = Path(__file__).parents[3]

DPRINT = {
    "excludes": [".mise/locks/"],
    "plugins": [
        "npm:@dprint/json@0.26.0",
        "npm:@dprint/toml@0.10.0",
        "npm:dprint-plugin-yaml@0.6.0",
        "npm:@dprint/dockerfile@0.8.0",
    ],
}
RUMDL = """\
[MD013]
reflow = true
code-blocks = false
headings = false
"""


class TestRuff:
    def test_the_adr_003_rules_are_the_ones_common_ignores(self) -> None:
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        assert set(pyproject["tool"]["ruff"]["lint"]["ignore"]) == ADR_003_IGNORES

    def test_a_rule_set_short_of_all_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('select = ["ALL"]', 'select = ["E", "F"]')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.RUFF_CONFIG,
        ]

    def test_a_rule_adr_003_ignores_left_on_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('"S603", "S607",', '"S603",')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.RUFF_CONFIG,
        ]

    def test_an_exception_of_the_projects_own_passes(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('"S603", "S607",', '"S603", "S607", "DTZ001",')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == []

    def test_a_missing_preview_rule_and_refactoring_ignore_are_reported(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace('extend-select = ["PLW1514"]\n', "").replace(
            '"tmp-refactoring/**" = ["INP001"]',
            '"tests/**" = ["S101"]',
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.RUFF_CONFIG,
            SetupRule.RUFF_CONFIG,
        ]

    def test_a_project_without_python_has_no_ruff_to_configure(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = '[project]\nname = "site"\nrequires-python = ">=3.15"\n'
        assert SetupRule.RUFF_CONFIG not in lint_files(
            tmp_path,
            **{"pyproject.toml": pyproject},
        )


def _pytest_options(line: str) -> str:
    """Return the compliant pyproject.toml with *line* among pytest's options."""
    header = "[tool.pytest.ini_options]\n"
    return PYPROJECT.replace(header, f"{header}{line}\n")


class TestPytest:
    def test_parallel_workers_in_addopts_are_reported(self, tmp_path: Path) -> None:
        pyproject = _pytest_options('addopts = "-n auto -q"')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTEST_XDIST,
        ]

    def test_other_addopts_pass(self, tmp_path: Path) -> None:
        pyproject = _pytest_options('addopts = ["-q", "-ra"]')
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == []

    def test_each_missing_filter_for_open_resources_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = PYPROJECT.replace('  "error::ResourceWarning",\n', "")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTEST_OPEN_RESOURCES,
        ]

    def test_the_filters_count_in_pytests_own_table(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace("[tool.pytest.ini_options]", "[tool.pytest]")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == []


class TestPatchingFixture:
    def test_a_root_conftest_that_allows_patching_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_files(tmp_path, **{"tests/conftest.py": "import pytest\n"}) == [
            SetupRule.PATCHING_FIXTURE,
        ]

    def test_a_nested_conftest_that_reenables_patching_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        nested = "@pytest.fixture\ndef monkeypatch():\n    yield MonkeyPatch()\n"
        assert lint_files(tmp_path, **{"tests/slow/conftest.py": nested}) == [
            SetupRule.PATCHING_FIXTURE,
        ]

    def test_a_reasoned_comment_silences_a_nested_fixture(
        self,
        tmp_path: Path,
    ) -> None:
        nested = (
            "@pytest.fixture\n"
            "# iglootools: ignore=patching-fixture every test here isolates HOME\n"
            "def monkeypatch():\n    yield MonkeyPatch()\n"
        )
        assert lint_files(tmp_path, **{"tests/slow/conftest.py": nested}) == []


class TestBoundaries:
    def test_a_project_without_import_linter_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            '[tool.importlinter]\nroot_package = "demo"\n'
            "include_external_packages = true\n",
            "",
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.BOUNDARIES_CONFIG,
            SetupRule.BOUNDARIES_CONFIG,
        ]


class TestDprint:
    def test_a_complete_config_passes(self, tmp_path: Path) -> None:
        assert lint_files(tmp_path, **{"dprint.json": json.dumps(DPRINT)}) == []

    def test_a_missing_and_a_foreign_plugin_are_reported(self, tmp_path: Path) -> None:
        config = {
            "plugins": [
                "npm:@dprint/json@0.26.0",
                "npm:@dprint/toml@0.10.0",
                "npm:@dprint/markdown@0.20.0",
                "npm:@dprint/dockerfile@0.8.0",
            ],
        }
        assert lint_files(tmp_path, **{"dprint.json": json.dumps(config)}) == [
            SetupRule.DPRINT_CONFIG,
            SetupRule.DPRINT_CONFIG,
        ]

    def test_a_lock_another_tool_writes_must_be_excluded(
        self,
        tmp_path: Path,
    ) -> None:
        config = {**DPRINT, "excludes": []}
        assert lint_files(
            tmp_path,
            **{
                "dprint.json": json.dumps(config),
                ".mise/locks/npm-renovate/package.json": "{}",
                "pnpm-lock.yaml": "lockfileVersion: 9\n",
                "pnpm-workspace.yaml": "minimumReleaseAge: 20160\n",
            },
        ) == [SetupRule.DPRINT_CONFIG, SetupRule.DPRINT_CONFIG]


class TestRumdl:
    def test_the_shared_settings_pass(self, tmp_path: Path) -> None:
        assert lint_files(tmp_path, **{".rumdl.toml": RUMDL}) == []

    def test_a_default_left_unchanged_is_reported(self, tmp_path: Path) -> None:
        rumdl = RUMDL.replace("reflow = true", "")
        assert lint_files(tmp_path, **{".rumdl.toml": rumdl}) == [
            SetupRule.RUMDL_CONFIG,
        ]

    def test_a_skill_needs_md041_off(self, tmp_path: Path) -> None:
        skill = "---\nname: audit\n---\n\nAudit.\n"
        exempt = RUMDL + '\n[per-file-ignores]\n"skills/**/SKILL.md" = ["MD041"]\n'
        assert lint_files(
            tmp_path,
            **{".rumdl.toml": RUMDL, "skills/audit/SKILL.md": skill},
        ) == [SetupRule.RUMDL_CONFIG]
        assert (
            lint_files(
                tmp_path / "exempt",
                **{".rumdl.toml": exempt, "skills/audit/SKILL.md": skill},
            )
            == []
        )

    def test_the_generated_cli_reference_must_be_excluded(
        self,
        tmp_path: Path,
    ) -> None:
        reference = "# CLI reference\n"
        excluded = RUMDL + '\n[global]\nexclude = ["docs/cli-reference.md"]\n'
        assert lint_files(
            tmp_path,
            **{".rumdl.toml": RUMDL, "docs/cli-reference.md": reference},
        ) == [SetupRule.RUMDL_CONFIG]
        assert (
            lint_files(
                tmp_path / "excluded",
                **{".rumdl.toml": excluded, "docs/cli-reference.md": reference},
            )
            == []
        )

    def test_a_configured_cli_reference_must_be_excluded(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = (
            PYPROJECT + '\n[tool.iglootools.docs]\ncli-reference = "docs/cli.md"\n'
        )
        assert lint_files(
            tmp_path,
            **{
                "pyproject.toml": pyproject,
                ".rumdl.toml": RUMDL,
                "docs/cli.md": "# CLI\n",
            },
        ) == [SetupRule.RUMDL_CONFIG]


class TestMise:
    def test_a_committed_lock_needs_the_lockfile_setting(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_files(tmp_path, **{"mise.lock": "[tools]\n"}) == [
            SetupRule.MISE_LOCKFILE,
        ]
        mise = MISE.replace("[settings]\n", "[settings]\nlockfile = true\n")
        assert (
            lint_files(
                tmp_path / "locked",
                **{"mise.lock": "[tools]\n", "mise.toml": mise},
            )
            == []
        )

    def test_mise_without_the_release_hold_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('minimum_release_age = "14d"\n', "")
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.RELEASE_AGE]

    def test_a_shorter_release_hold_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace('minimum_release_age = "14d"', 'minimum_release_age = "1d"')
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [SetupRule.RELEASE_AGE]

    def test_uv_without_the_release_hold_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('exclude-newer = "14 days"\n', "")
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.RELEASE_AGE,
        ]

    def test_uv_needs_no_release_hold_without_a_uv_lock(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace('exclude-newer = "14 days"\n', "")
        assert (
            lint_files(tmp_path, **{"pyproject.toml": pyproject, "uv.lock": None}) == []
        )

    def test_a_pnpm_project_without_the_release_hold_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_files(
            tmp_path,
            **{"pnpm-lock.yaml": "lockfileVersion: '9.0'\n"},
        ) == [SetupRule.RELEASE_AGE]

    def test_a_pnpm_project_holds_releases_14_days_in_minutes(
        self,
        tmp_path: Path,
    ) -> None:
        lock = {"pnpm-lock.yaml": "lockfileVersion: '9.0'\n"}
        assert (
            lint_files(
                tmp_path / "held",
                **lock,
                **{"pnpm-workspace.yaml": "minimumReleaseAge: 20160\n"},
            )
            == []
        )
        assert lint_files(
            tmp_path / "short",
            **lock,
            **{"pnpm-workspace.yaml": "minimumReleaseAge: 1440 # a day\n"},
        ) == [SetupRule.RELEASE_AGE]

    def test_an_exception_past_the_hold_is_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT.replace(
            'exclude-newer = "14 days"\n',
            'exclude-newer = "14 days"\nexclude-newer-package = {'
            ' old = "2020-01-01T00:00:00Z", recent = "2100-01-01T00:00:00Z",'
            " unheld = false }\n",
        )
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.RELEASE_AGE_EXCEPTION,
        ]

    def test_a_file_task_that_is_not_executable_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        assert lint_project_files(
            tmp_path,
            {"mise-tasks/renovate-dry-run": SHELL_TASK},
            executable=False,
        ) == [SetupRule.FILE_TASK]

    def test_a_shell_task_needs_bash_in_strict_mode(self, tmp_path: Path) -> None:
        assert lint_files(
            tmp_path,
            **{"mise-tasks/renovate-dry-run": "#!/bin/sh\nrenovate\n"},
        ) == [SetupRule.FILE_TASK, SetupRule.FILE_TASK]

    def test_a_task_in_another_language_is_not_held_to_bash(
        self,
        tmp_path: Path,
    ) -> None:
        script = "#!/usr/bin/env python3\nprint('hi')\n"
        assert lint_files(tmp_path, **{"mise-tasks/renovate-dry-run": script}) == []


class TestRenovateTool:
    def test_renovate_without_re2_is_reported(self, tmp_path: Path) -> None:
        mise = MISE.replace(', allow_builds = ["re2"]', "")
        assert lint_files(tmp_path, **{"mise.toml": mise}) == [
            SetupRule.RENOVATE_TOOL,
        ]

    def test_a_project_without_renovate_needs_no_pin(self, tmp_path: Path) -> None:
        mise = MISE.replace(', allow_builds = ["re2"]', "")
        assert SetupRule.RENOVATE_TOOL not in lint_files(
            tmp_path,
            **{"mise.toml": mise, "renovate.json": None},
        )


DIGEST = "sha256:" + "0" * 64


class TestImageDigests:
    def test_an_image_pinned_by_digest_passes(self, tmp_path: Path) -> None:
        dockerfile = f"FROM debian:13.8@{DIGEST}\nRUN true\n"
        assert lint_files(tmp_path, Dockerfile=dockerfile) == []

    def test_an_image_pinned_by_tag_alone_is_reported(self, tmp_path: Path) -> None:
        assert lint_files(
            tmp_path,
            **{"docker/Dockerfile.test": "FROM debian:13.8\n"},
        ) == [
            SetupRule.IMAGE_DIGEST,
        ]

    def test_an_image_copied_from_is_held_to_it_too(self, tmp_path: Path) -> None:
        dockerfile = (
            f"FROM debian:13.8@{DIGEST}\n"
            "COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/\n"
        )
        assert lint_files(tmp_path, Dockerfile=dockerfile) == [
            SetupRule.IMAGE_DIGEST,
        ]

    def test_scratch_stages_and_arguments_are_not_images(
        self,
        tmp_path: Path,
    ) -> None:
        dockerfile = (
            f"FROM --platform=linux/amd64 python:3.15-slim@{DIGEST} AS build\n"
            "ARG BASE\n"
            "FROM ${BASE}\n"
            "FROM scratch\n"
            "COPY --from=build /app /app\n"
            "COPY --from=0 /etc /etc\n"
        )
        assert lint_files(tmp_path, Dockerfile=dockerfile) == []

    def test_the_dev_container_image_is_held_to_it(self, tmp_path: Path) -> None:
        devcontainer = '{"image": "mcr.microsoft.com/devcontainers/base:ubuntu"}'
        assert SetupRule.IMAGE_DIGEST in lint_files(
            tmp_path,
            **{".devcontainer/devcontainer.json": devcontainer},
        )

    def test_a_commented_exception_silences_it(self, tmp_path: Path) -> None:
        dockerfile = "FROM debian:13.8  # iglootools: ignore=image-digest a demo\n"
        assert lint_files(tmp_path, Dockerfile=dockerfile) == []
