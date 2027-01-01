from collections.abc import Callable
from pathlib import Path

import pytest

from iglootools.projectfacts.declared import (
    ANY_NAME,
    FAMILY,
    SETTINGS,
    Setting,
    SettingType,
)
from iglootools.projectfacts.errors import ProjectError, ProjectErrorKind
from iglootools.projectfacts.keyproblems import (
    KeyProblem,
    KeyProblemKind,
    find_key_problems,
)
from iglootools.projectfacts.metadata import load_project
from iglootools.projectfacts.settings import load_settings

_VALID = {
    SettingType.STRING: '"unit"',  # as default-runtime, the runtime _key() names
    SettingType.STRINGS: '["x"]',
    SettingType.BOOLEAN: "true",
    SettingType.INTEGER: "2",
}
_CHOICES = {f"workflows.retry.{ANY_NAME}.when": '"no-runner"'}
"""A valid value of each setting that takes only some of its type's."""
_REQUIRED_WITH = {
    f"commands.{FAMILY}.{ANY_NAME}.run": 'description = "x"\n',
    f"commands.{FAMILY}.{ANY_NAME}.description": 'run = "x"\n',
}
"""What else the table of a setting must hold, or that is the error."""
_WRONG_TYPE = {
    SettingType.STRING: "1",
    SettingType.STRINGS: '"x"',
    SettingType.BOOLEAN: '"x"',
    SettingType.INTEGER: '"x"',
}


def _valid(setting: Setting) -> str:
    return _CHOICES.get(setting.key, _VALID[setting.type])


def _key(setting: Setting) -> str:
    return setting.key.replace(ANY_NAME, "unit").replace(FAMILY, "lint")


def _toml_line(setting: Setting, value: str) -> str:
    *tables, leaf = _key(setting).split(".")
    header = ".".join(("tool", "iglootools", *tables))
    return f"[{header}]\n{_REQUIRED_WITH.get(setting.key, '')}{leaf} = {value}\n"


def _write(root: Path, body: str) -> Path:
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "x"\n{body}',
        encoding="utf-8",
    )
    return root


def _load_errors(root: Path) -> set[tuple[ProjectErrorKind, str | None]]:
    def error_of(
        load: Callable[[Path], object],
    ) -> tuple[ProjectErrorKind, str | None] | None:
        try:
            load(root)
        except ProjectError as error:
            return (error.kind, error.setting)
        return None

    return {
        error
        for error in (error_of(load_project), error_of(load_settings))
        if error is not None
    }


class TestSettings:
    def test_every_key_is_listed_once(self) -> None:
        keys = [setting.key for setting in SETTINGS]
        assert len(keys) == len(set(keys))

    @pytest.mark.parametrize("setting", SETTINGS, ids=lambda s: s.key)
    def test_every_setting_says_its_default_and_what_it_changes(
        self,
        setting: Setting,
    ) -> None:
        assert setting.default.strip()
        assert setting.effect.strip().endswith(".")

    @pytest.mark.parametrize("setting", SETTINGS, ids=lambda s: s.key)
    def test_every_setting_is_read_and_checked_for_its_type(
        self,
        tmp_path: Path,
        setting: Setting,
    ) -> None:
        root = _write(tmp_path, _toml_line(setting, _WRONG_TYPE[setting.type]))
        leaf = setting.key.rsplit(".", 1)[-1]
        assert (ProjectErrorKind.INVALID_SETTING, leaf) in _load_errors(root)

    def test_every_setting_together_is_accepted(self, tmp_path: Path) -> None:
        root = _write(
            tmp_path,
            "[tool]\n"
            + "".join(
                f"iglootools.{_key(setting)} = {_valid(setting)}\n"
                for setting in SETTINGS
            ),
        )
        assert _load_errors(root) == set()


class TestKeyProblems:
    def test_a_known_setting_and_a_named_suite_have_none(self) -> None:
        table = {
            "package": "x",
            "docs": {"toc-exclude": []},
            "test": {"suites": {"e2e-docker": {"needs": ["docker"]}}},
        }
        assert find_key_problems(table) == ()

    def test_an_unknown_key_is_named_from_the_iglootools_table(self) -> None:
        table = {"docs": {"toc-exclud": []}, "nope": {"a": 1}}
        assert find_key_problems(table) == (
            KeyProblem(KeyProblemKind.UNKNOWN, "docs.toc-exclud"),
            KeyProblem(KeyProblemKind.UNKNOWN, "nope"),
        )

    def test_a_value_where_settings_need_a_table_is_reported(self) -> None:
        assert find_key_problems({"docs": "x"}) == (
            KeyProblem(KeyProblemKind.NOT_A_TABLE, "docs"),
        )

    def test_a_command_family_that_does_not_exist_is_unknown(self) -> None:
        command = {"run": "x", "description": "x"}
        assert find_key_problems({"commands": {"build": {"x": command}}}) == (
            KeyProblem(KeyProblemKind.UNKNOWN, "commands.build"),
        )


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (
            "[tool.iglootools.docs]\ntoc-exclud = []\n",
            (ProjectErrorKind.UNKNOWN_SETTING, "docs.toc-exclud"),
        ),
        (
            '[tool.iglootools]\ndocs = "x"\n',
            (ProjectErrorKind.INVALID_SETTING, "docs"),
        ),
    ],
    ids=["unknown", "not-a-table"],
)
def test_a_key_no_setting_has_fails_every_loader(
    tmp_path: Path,
    body: str,
    error: tuple[ProjectErrorKind, str],
) -> None:
    assert _load_errors(_write(tmp_path, body)) == {error}
