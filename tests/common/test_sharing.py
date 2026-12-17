import json
from pathlib import Path

import pytest

from iglootools.common import sharing
from iglootools.common.sharing import SharingError, Unshared, UnsharedKind

MISE = '[env]\nCLAUDE_CODE_PLUGIN_DIRS = "{{config_root}}"\n'


def _common(root: Path, *, mise: str = MISE, settings: object = None) -> Path:
    (root / "hooks").mkdir()
    (root / "hooks" / "hooks.json").write_text("{}", encoding="utf-8")
    (root / "hooks" / "remind.sh").write_text("", encoding="utf-8")
    (root / "skills" / "audit-pr").mkdir(parents=True)
    (root / "agents").mkdir()
    (root / "agents" / "auditor.md").write_text("", encoding="utf-8")
    (root / "mise.toml").write_text(mise, encoding="utf-8")
    if settings is not None:
        (root / ".claude").mkdir()
        (root / sharing.PROJECT_SETTINGS).write_text(
            json.dumps(settings),
            encoding="utf-8",
        )
    return root


def test_find_unshared_is_empty_when_common_loads_the_plugin(tmp_path: Path) -> None:
    root = _common(tmp_path, settings={"enabledPlugins": {"pyright-lsp@x": True}})
    (root / ".claude" / "skills" / "audit-consistency-build").mkdir(parents=True)
    (root / ".claude" / "agents").mkdir()
    (root / ".claude" / "agents" / "consistency-auditor.md").write_text(
        "",
        encoding="utf-8",
    )
    assert sharing.find_unshared(root) == []


@pytest.mark.parametrize("mise", ["", "[env]\nCLAUDE_CODE_PLUGIN_DIRS = '.'\n"])
def test_find_unshared_reports_mise_not_pointing_at_the_checkout(
    tmp_path: Path,
    mise: str,
) -> None:
    assert sharing.find_unshared(_common(tmp_path, mise=mise)) == [
        Unshared(UnsharedKind.NO_PLUGIN_DIR, sharing.MISE_CONFIG),
    ]


def test_find_unshared_reports_the_released_plugin_enabled(tmp_path: Path) -> None:
    settings = {"enabledPlugins": {sharing.RELEASED_PLUGIN: True}}
    assert sharing.find_unshared(_common(tmp_path, settings=settings)) == [
        Unshared(
            UnsharedKind.RELEASED_PLUGIN,
            sharing.PROJECT_SETTINGS,
            sharing.RELEASED_PLUGIN,
        ),
    ]


def test_find_unshared_reports_a_plugin_hook_wired_again(tmp_path: Path) -> None:
    handler = {"type": "command", "command": '"${CLAUDE_PROJECT_DIR}/hooks/remind.sh"'}
    settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [handler]}]}}
    assert sharing.find_unshared(_common(tmp_path, settings=settings)) == [
        Unshared(UnsharedKind.WIRED_HOOK, sharing.PROJECT_SETTINGS, "remind.sh"),
    ]


def test_find_unshared_reports_a_skill_and_an_agent_shadowing_the_plugins(
    tmp_path: Path,
) -> None:
    root = _common(tmp_path)
    (root / ".claude" / "skills" / "audit-pr").mkdir(parents=True)
    (root / ".claude" / "agents").mkdir()
    (root / ".claude" / "agents" / "auditor.md").write_text("", encoding="utf-8")
    assert sharing.find_unshared(root) == [
        Unshared(
            UnsharedKind.SHADOWED_SKILL,
            sharing.PROJECT_SKILLS_DIR / "audit-pr",
            "audit-pr",
        ),
        Unshared(
            UnsharedKind.SHADOWED_AGENT,
            sharing.PROJECT_AGENTS_DIR / "auditor.md",
            "auditor",
        ),
    ]


def test_find_unshared_fails_on_settings_that_are_not_a_json_object(
    tmp_path: Path,
) -> None:
    with pytest.raises(SharingError) as raised:
        sharing.find_unshared(_common(tmp_path, settings=[]))
    assert raised.value.path == sharing.PROJECT_SETTINGS


def test_common_itself_loads_the_plugin_from_the_checkout() -> None:
    root = Path(__file__).resolve().parents[2]
    assert sharing.find_unshared(root) == []
