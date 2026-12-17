"""
Check that common's own sessions use every hook, skill and agent the plugin ships.

Common's `mise.toml` points Claude Code at the checkout through
CLAUDE_CODE_PLUGIN_DIRS, so a session started there loads the plugin from the working
tree (docs/internals.md › Load the plugin from the working tree in common's own
sessions). The plugin then shares itself, and what can still go wrong is in common's
own files: the variable gone, the released plugin enabled beside it, a plugin hook
wired again in .claude/settings.json, or a project skill or agent that shadows the
plugin's under the same name.
"""

import json
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast

MISE_CONFIG = Path("mise.toml")
PROJECT_SETTINGS = Path(".claude/settings.json")
PLUGIN_DIRS_VARIABLE = "CLAUDE_CODE_PLUGIN_DIRS"
PLUGIN_DIRS_VALUE = "{{config_root}}"
RELEASED_PLUGIN = "iglootools@iglootools-plugins"
PLUGIN_HOOKS_DIR = Path("hooks")
PLUGIN_SKILLS_DIR = Path("skills")
PLUGIN_AGENTS_DIR = Path("agents")
PROJECT_SKILLS_DIR = Path(".claude/skills")
PROJECT_AGENTS_DIR = Path(".claude/agents")


class UnsharedKind(StrEnum):
    """What keeps common's own sessions from using the plugin as the branch has it."""

    NO_PLUGIN_DIR = "no-plugin-dir"
    """mise.toml does not set CLAUDE_CODE_PLUGIN_DIRS to the checkout."""
    RELEASED_PLUGIN = "released-plugin"
    """.claude/settings.json enables the released plugin, which would load beside it."""
    WIRED_HOOK = "wired-hook"
    """.claude/settings.json runs a plugin hook script, which then runs twice."""
    SHADOWED_SKILL = "shadowed-skill"
    """A project skill has the name of a plugin skill."""
    SHADOWED_AGENT = "shadowed-agent"
    """A project agent has the name of a plugin agent."""


@dataclass(frozen=True)
class Unshared:
    """One finding: its kind, the file it is in (relative), and the name it concerns."""

    kind: UnsharedKind
    path: Path
    name: str = ""


class SharingError(ValueError):
    """A file the check reads exists but is not valid: the file (relative), and why."""

    def __init__(self, path: Path, detail: str) -> None:
        """Build the error from the file and what is wrong with it."""
        super().__init__(f"{path}: {detail}")
        self.path = path
        self.detail = detail


def find_unshared(root: Path) -> list[Unshared]:
    """
    Return what keeps common's sessions at *root* from using the plugin's working tree.

    Empty when nothing does. Raises SharingError when mise.toml or
    .claude/settings.json exists but cannot be parsed.
    """
    settings = _load_settings(root)
    return [
        *_plugin_dir(root),
        *(
            [Unshared(UnsharedKind.RELEASED_PLUGIN, PROJECT_SETTINGS, RELEASED_PLUGIN)]
            if _enables_released_plugin(settings)
            else []
        ),
        *(
            Unshared(UnsharedKind.WIRED_HOOK, PROJECT_SETTINGS, script)
            for script in _wired_scripts(settings, _names(root / PLUGIN_HOOKS_DIR))
        ),
        *(
            Unshared(UnsharedKind.SHADOWED_SKILL, PROJECT_SKILLS_DIR / name, name)
            for name in sorted(
                _names(root / PROJECT_SKILLS_DIR) & _names(root / PLUGIN_SKILLS_DIR),
            )
        ),
        *(
            Unshared(
                UnsharedKind.SHADOWED_AGENT,
                PROJECT_AGENTS_DIR / f"{name}.md",
                name,
            )
            for name in sorted(
                _agents(root / PROJECT_AGENTS_DIR) & _agents(root / PLUGIN_AGENTS_DIR),
            )
        ),
    ]


def _plugin_dir(root: Path) -> list[Unshared]:
    path = root / MISE_CONFIG
    if not path.is_file():
        return [Unshared(UnsharedKind.NO_PLUGIN_DIR, MISE_CONFIG)]
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise SharingError(MISE_CONFIG, str(error)) from error
    env: object = config.get("env", {})
    value = (
        cast("dict[str, object]", env).get(PLUGIN_DIRS_VARIABLE)
        if isinstance(env, dict)
        else None
    )
    return (
        []
        if value == PLUGIN_DIRS_VALUE
        else [Unshared(UnsharedKind.NO_PLUGIN_DIR, MISE_CONFIG)]
    )


def _load_settings(root: Path) -> dict[str, object]:
    path = root / PROJECT_SETTINGS
    if not path.is_file():
        return {}
    try:
        settings: object = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SharingError(PROJECT_SETTINGS, str(error)) from error
    if not isinstance(settings, dict):
        raise SharingError(PROJECT_SETTINGS, "not a JSON object")
    return cast("dict[str, object]", settings)


def _enables_released_plugin(settings: dict[str, object]) -> bool:
    enabled = settings.get("enabledPlugins")
    return (
        isinstance(enabled, dict)
        and cast("dict[str, object]", enabled).get(RELEASED_PLUGIN) is True
    )


def _wired_scripts(settings: dict[str, object], scripts: set[str]) -> list[str]:
    """Return each plugin hook script a command in *settings*' hooks runs, sorted."""
    commands = _commands(settings.get("hooks"))
    return sorted(
        script
        for script in scripts
        if any(f"{PLUGIN_HOOKS_DIR}/{script}" in command for command in commands)
    )


def _commands(value: object) -> list[str]:
    """Return every `command` string anywhere in *value*."""
    match value:
        case dict():
            fields = cast("dict[str, object]", value)
            command = fields.get("command")
            return [
                *([command] if isinstance(command, str) else []),
                *(
                    found
                    for key, item in fields.items()
                    if key != "command"
                    for found in _commands(item)
                ),
            ]
        case list():
            return [
                found
                for item in cast("list[object]", value)
                for found in _commands(item)
            ]
        case _:
            return []


def _names(directory: Path) -> set[str]:
    return (
        {entry.name for entry in directory.iterdir()} if directory.is_dir() else set()
    )


def _agents(directory: Path) -> set[str]:
    return (
        {entry.stem for entry in directory.glob("*.md")}
        if directory.is_dir()
        else set()
    )
