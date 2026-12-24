from pathlib import Path

import pytest

from iglootools.adoption import toolrenames

MARKER = "      # renovate: datasource=github-releases depName=jdx/mise\n"
LOCKED = "\n[settings]\nlockfile = true\n"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('jactionlint = "2.6.0"', 'arbitre = "3.1.0"'),
        ('"github:jdx/arbitre" = "3.2.0"', 'arbitre = "3.2.0"'),
        (
            '"github:jdx/arbitre" = { version = "3.1.0", version_prefix = "v" }',
            'arbitre = "3.1.0"',
        ),
    ],
)
def test_a_renamed_tool_is_pinned_by_its_new_name(before: str, after: str) -> None:
    text = "# lints\n[tools]\njq = '1.8.2'\n{}\nuv = '0.13.13' # uv\n"
    assert toolrenames.rename(text.format(before)) == (text.format(after), 1)


@pytest.mark.parametrize(
    "text",
    [
        '[tools]\narbitre = "3.1.0"\n',
        '[tools]\narbitre = "3.1.0"\njactionlint = "2.6.0"\n',
        '[tools.jactionlint]\nversion = "2.6.0"\n',
        '[tools\njactionlint = "2.6.0"\n',
        '[env]\njactionlint = "2.6.0"\n',
    ],
    ids=["renamed", "both", "table", "malformed", "not a tool"],
)
def test_a_pin_that_cannot_be_renamed_safely_is_left(text: str) -> None:
    assert toolrenames.rename(text) == (text, 0)


@pytest.mark.parametrize(
    ("version", "raised", "count"),
    [
        ("2026.9.4", toolrenames.MINIMUM_MISE, 1),
        (toolrenames.MINIMUM_MISE, toolrenames.MINIMUM_MISE, 0),
        ("2027.1.0", "2027.1.0", 0),
        ("${{ inputs.mise-version }}", "${{ inputs.mise-version }}", 0),
    ],
)
def test_mise_is_raised_only_below_the_minimum(
    version: str,
    raised: str,
    count: int,
) -> None:
    text = f"{MARKER}      version: {{}}\n      cache: true\n"
    found = toolrenames.raise_mise(text.format(version))
    assert found == (text.format(raised), count)


def test_a_config_already_under_the_new_name_is_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / ".github").mkdir()
    old, new = Path(".github/jactionlint.yaml"), Path(".github/arbitre.yaml")
    (tmp_path / old).touch()
    assert toolrenames.moved_configs(tmp_path) == {old: new}
    (tmp_path / new).touch()
    assert toolrenames.moved_configs(tmp_path) == {}


def test_tools_are_locked_again_when_they_change_or_have_no_lock(
    tmp_path: Path,
) -> None:
    current = f'[tools]\njq = "1.8.2"\n{LOCKED}'
    assert not toolrenames.needs_locking(tmp_path, current)
    (tmp_path / "mise.toml").write_text(current)
    assert toolrenames.needs_locking(tmp_path, current)
    (tmp_path / "mise.lock").touch()
    assert not toolrenames.needs_locking(tmp_path, f"# only a comment\n{current}")
    assert toolrenames.needs_locking(tmp_path, current.replace("1.8.2", "1.8.3"))
    assert not toolrenames.needs_locking(tmp_path, '[tools]\njq = "1.8.3"\n')
