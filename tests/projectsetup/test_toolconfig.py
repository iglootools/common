import tomllib
from pathlib import Path

from iglootools.projectsetup.rules import SetupRule
from iglootools.projectsetup.toolconfig import ADR_003_IGNORES
from tests.projectsetup.test_rules import (
    PYPROJECT,
    lint_files,
)

ROOT = Path(__file__).parents[2]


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


class TestPytest:
    def test_parallel_workers_in_addopts_are_reported(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT + '\n[tool.pytest.ini_options]\naddopts = "-n auto -q"\n'
        assert lint_files(tmp_path, **{"pyproject.toml": pyproject}) == [
            SetupRule.PYTEST_XDIST,
        ]

    def test_other_addopts_pass(self, tmp_path: Path) -> None:
        pyproject = PYPROJECT + '\n[tool.pytest.ini_options]\naddopts = ["-q", "-ra"]\n'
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
