import json
from pathlib import Path

import pytest

from iglootools.common.plugin import hooks
from iglootools.common.plugin.hooks import HooksError, HooksErrorKind

WIRED = {"hooks/push.sh": True, "hooks/start.sh": False}


def _handler(script: str, **fields: object) -> dict[str, object]:
    return {"type": "command", **fields, "command": f'"{hooks.PLUGIN_ROOT}{script}"'}


def _plugin() -> hooks.Json:
    return {
        "SessionStart": [{"matcher": "startup", "hooks": [_handler("hooks/start.sh")]}],
        "PreToolUse": [
            {
                "matcher": "Bash",
                "hooks": [
                    _handler("hooks/start.sh", **{"if": "Bash(gh pr create*)"}),
                    _handler("hooks/push.sh", **{"if": "Bash(git push*)"}),
                ],
            },
        ],
    }


def test_build_project_hooks_keeps_only_wired_scripts_rooted_at_the_project() -> None:
    assert hooks.build_project_hooks(_plugin(), WIRED) == {
        "PreToolUse": [
            {
                "matcher": "Bash",
                "hooks": [
                    {
                        "type": "command",
                        "if": "Bash(git push*)",
                        "command": f'"{hooks.PROJECT_DIR}hooks/push.sh"',
                    },
                ],
            },
        ],
    }


def test_build_project_hooks_fails_on_a_script_wired_does_not_name() -> None:
    with pytest.raises(HooksError) as raised:
        hooks.build_project_hooks(_plugin(), {"hooks/push.sh": True})
    assert raised.value.kind == HooksErrorKind.UNDECLARED_SCRIPT
    assert raised.value.detail == "hooks/start.sh"


def test_build_project_hooks_fails_on_a_command_that_is_not_a_plugin_script() -> None:
    plugin = {"Stop": [{"hooks": [{"type": "command", "command": "echo done"}]}]}
    with pytest.raises(HooksError) as raised:
        hooks.build_project_hooks(plugin, WIRED)
    assert raised.value.kind == HooksErrorKind.NOT_A_SCRIPT


def test_build_settings_replaces_the_hooks_and_keeps_the_other_keys() -> None:
    settings: hooks.Json = {"enabledPlugins": {"x@y": True}, "hooks": {"Stop": []}}
    assert hooks.build_settings(settings, {"PreToolUse": []}) == {
        "enabledPlugins": {"x@y": True},
        "hooks": {"PreToolUse": []},
    }


def test_build_settings_drops_the_hooks_key_when_nothing_is_wired() -> None:
    assert hooks.build_settings({"hooks": {"Stop": []}}, {}) == {}


def test_save_settings_writes_what_load_settings_reads(tmp_path: Path) -> None:
    settings: hooks.Json = {"hooks": hooks.build_project_hooks(_plugin(), WIRED)}
    hooks.save_settings(tmp_path, settings)
    assert hooks.load_settings(tmp_path) == settings
    assert [path.name for path in (tmp_path / ".claude").iterdir()] == ["settings.json"]


def test_load_settings_is_empty_when_the_file_is_missing(tmp_path: Path) -> None:
    assert hooks.load_settings(tmp_path) == {}


def test_load_settings_fails_on_a_file_that_is_not_a_json_object(
    tmp_path: Path,
) -> None:
    (tmp_path / ".claude").mkdir()
    (tmp_path / hooks.PROJECT_SETTINGS).write_text("[]\n", encoding="utf-8")
    with pytest.raises(HooksError) as raised:
        hooks.load_settings(tmp_path)
    assert raised.value.kind == HooksErrorKind.UNREADABLE
    assert raised.value.path == hooks.PROJECT_SETTINGS


def test_load_plugin_hooks_fails_without_a_hooks_object(tmp_path: Path) -> None:
    (tmp_path / "hooks").mkdir()
    (tmp_path / hooks.PLUGIN_HOOKS).write_text(
        json.dumps({"description": "d"}),
        encoding="utf-8",
    )
    with pytest.raises(HooksError) as raised:
        hooks.load_plugin_hooks(tmp_path)
    assert raised.value.kind == HooksErrorKind.UNREADABLE


def test_every_script_the_plugin_runs_is_declared() -> None:
    root = Path(__file__).resolve().parents[3]
    hooks.build_project_hooks(hooks.load_plugin_hooks(root))
