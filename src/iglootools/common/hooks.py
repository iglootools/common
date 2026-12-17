"""
Generate the hooks in common's own .claude/settings.json from the plugin's hooks.json.

Common does not load its own plugin (docs/internals.md), so a plugin hook it wants in
its own sessions is wired again in .claude/settings.json. Generating that wiring keeps
the two from drifting: the same event, matcher and `if`, with the script read from
the project rather than the plugin. WIRED_IN_PROJECT says which scripts are wired, and
every script the plugin runs must be in it, so a new hook is a decision, not an
omission.
"""

import json
import tempfile
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import cast

PLUGIN_HOOKS = Path("hooks/hooks.json")
PROJECT_SETTINGS = Path(".claude/settings.json")
PLUGIN_ROOT = "${CLAUDE_PLUGIN_ROOT}/"
PROJECT_DIR = "${CLAUDE_PROJECT_DIR}/"

type Json = dict[str, object]

# Each script the plugin's hooks run, relative to the plugin root, and whether common
# wires it in its own sessions.
WIRED_IN_PROJECT: Mapping[str, bool] = {
    # AGENTS.md has the agent read the indexes from the working tree instead
    # (docs/internals.md › How common applies its own guidelines).
    "hooks/load-guideline-indexes.sh": False,
    # It points at /iglootools:audit-pr, which common has only under
    # `claude --plugin-dir .`, and that loads this hook with it.
    "hooks/remind-audit-pr.sh": False,
    # Common's subagents need the indexes as much as anyone's; read from the project.
    "hooks/brief-subagent.sh": True,
    "hooks/remind-clean-branch.sh": True,
    "hooks/remind-pr-description.sh": True,
}


class HooksErrorKind(StrEnum):
    """Why the project's hooks could not be generated."""

    UNREADABLE = "unreadable"
    NOT_A_SCRIPT = "not-a-script"
    UNDECLARED_SCRIPT = "undeclared-script"


class HooksError(ValueError):
    """The plugin's hooks or the project's settings cannot be used: kind and detail."""

    def __init__(self, kind: HooksErrorKind, path: Path, detail: str) -> None:
        """Build the error from its kind, the file it concerns (relative), and why."""
        super().__init__(f"{kind}: {path}: {detail}")
        self.kind = kind
        self.path = path
        self.detail = detail


def load_plugin_hooks(root: Path) -> Json:
    """
    Read the `hooks` object of the plugin's hooks.json under *root*.

    Raises FileNotFoundError when there is no hooks.json, and HooksError when it is not
    a JSON object with a `hooks` object.
    """
    hooks = _load_object(root, PLUGIN_HOOKS, missing_ok=False).get("hooks")
    if not isinstance(hooks, dict):
        raise HooksError(HooksErrorKind.UNREADABLE, PLUGIN_HOOKS, "no `hooks` object")
    return cast("Json", hooks)


def load_settings(root: Path) -> Json:
    """
    Read the project's .claude/settings.json under *root*; empty when it is missing.

    Raises HooksError when it exists but is not a JSON object.
    """
    return _load_object(root, PROJECT_SETTINGS, missing_ok=True)


def build_project_hooks(
    plugin_hooks: Mapping[str, object],
    wired: Mapping[str, bool] = WIRED_IN_PROJECT,
) -> Json:
    """
    Return the `hooks` object for the project: the plugin's, filtered to *wired*.

    Each handler that runs a wired script is kept with every field as it is, its
    command rooted at the project instead of the plugin. A matcher group left without
    a handler is dropped, and so is an event left without a group. Raises HooksError
    when a handler does not run a script from the plugin, or runs one *wired* does
    not name.
    """
    events = {
        event: _project_groups(cast("list[Json]", groups), wired)
        for event, groups in plugin_hooks.items()
    }
    return {event: groups for event, groups in events.items() if groups}


def build_settings(
    settings: Mapping[str, object],
    hooks: Mapping[str, object],
) -> Json:
    """Return *settings* with its `hooks` replaced by *hooks*, or removed when empty."""
    rest = {key: value for key, value in settings.items() if key != "hooks"}
    return {**rest, "hooks": hooks} if hooks else rest


def save_settings(root: Path, settings: Json) -> None:
    """
    Write *settings* to the project's .claude/settings.json under *root*.

    The file is replaced by renaming a temporary file over it, so a failed write
    leaves the previous one whole.
    """
    path = root / PROJECT_SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        delete=False,
    ) as file:
        file.write(text)
    Path(file.name).replace(path)


def _project_groups(groups: list[Json], wired: Mapping[str, bool]) -> list[Json]:
    kept = [
        {**group, "hooks": _project_handlers(cast("list[Json]", group["hooks"]), wired)}
        for group in groups
    ]
    return [group for group in kept if group["hooks"]]


def _project_handlers(handlers: list[Json], wired: Mapping[str, bool]) -> list[Json]:
    scripts = [_script(handler) for handler in handlers]
    return [
        {**handler, "command": f'"{PROJECT_DIR}{script}"'}
        for handler, script in zip(handlers, scripts, strict=True)
        if _is_wired(script, wired)
    ]


def _script(handler: Json) -> str:
    command = handler.get("command")
    match command:
        case str() if command.startswith(f'"{PLUGIN_ROOT}') and command.endswith('"'):
            return command[len(PLUGIN_ROOT) + 1 : -1]
        case _:
            raise HooksError(
                HooksErrorKind.NOT_A_SCRIPT,
                PLUGIN_HOOKS,
                f"{command!r} is not a script under {PLUGIN_ROOT}, quoted",
            )


def _is_wired(script: str, wired: Mapping[str, bool]) -> bool:
    if script not in wired:
        raise HooksError(HooksErrorKind.UNDECLARED_SCRIPT, PLUGIN_HOOKS, script)
    return wired[script]


def _load_object(root: Path, name: Path, *, missing_ok: bool) -> Json:
    path = root / name
    if missing_ok and not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise HooksError(HooksErrorKind.UNREADABLE, name, str(error)) from error
    if not isinstance(value, dict):
        raise HooksError(HooksErrorKind.UNREADABLE, name, "not a JSON object")
    return cast("Json", value)
