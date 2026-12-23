"""
Read the Claude Code plugins a project enables, and judge an install against a release.

A project commits which plugins it enables in `.claude/settings.json`, but which version
it loads is recorded on each machine; iglootools.workspace.plugins installs and updates
them. After an adopt, the iglootools plugin is classified against the adopted release.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast, override

MARKETPLACE = "iglootools-plugins"
PLUGIN = f"iglootools@{MARKETPLACE}"
SETTINGS = Path(".claude/settings.json")

TY_LSP = "ty-lsp@iglootools-plugins"
PROJECT_PLUGINS = (TY_LSP,)
"""
The plugins every project with Python code enables, and no machine installs at user
scope (claude-code.md › Install ty-lsp at project scope wherever there is Python).
"""

MARKETPLACE = "iglootools-plugins"
MARKETPLACE_SOURCE: dict[str, object] = {
    "source": {"source": "github", "repo": "iglootools/common"},
}
"""How a project declares common's marketplace under `extraKnownMarketplaces`."""

RETIRED_PLUGINS = ("pyright-lsp@claude-plugins-official",)
"""
The plugins a project enabled before PROJECT_PLUGINS replaced them, and disables.

Two language servers for the same files clash: Claude Code keeps the first that
registers, so pyright-lsp would hide ty-lsp.
"""


class PluginFailureKind(StrEnum):
    """How reading the project's settings or running `claude plugin` went wrong."""

    UNREADABLE_SETTINGS = "unreadable-settings"
    INVALID_SETTINGS = "invalid-settings"
    COMMAND_FAILED = "command-failed"
    INVALID_OUTPUT = "invalid-output"


class PluginError(RuntimeError):
    """
    The project's plugin could not be checked or updated, with the fields its kind uses.

    *path* is the settings file that could not be read (UNREADABLE_SETTINGS) or is
    not a JSON object (INVALID_SETTINGS); *command* the `claude` command that failed
    (COMMAND_FAILED) or printed no JSON (INVALID_OUTPUT). *output* is what the
    command, the JSON parser or the system said, empty when nothing was.
    """

    def __init__(
        self,
        kind: PluginFailureKind,
        *,
        path: Path | None = None,
        command: Sequence[str] = (),
        output: str = "",
    ) -> None:
        """Build the error from its kind and the fields that kind uses."""
        super().__init__(kind)
        self.kind = kind
        self.path = path
        self.command = tuple(command)
        self.output = output

    @override
    def __str__(self) -> str:
        """Return a plain fallback for logs and tracebacks; the CLI words the error."""
        return (
            f"{self.kind}: path={self.path} command={list(self.command)!r}"
            f" output={self.output!r}"
        )


class Sync(StrEnum):
    """Where an update left the plugin, measured against the adopted release."""

    CURRENT = "current"
    OTHER_VERSION = "other-version"
    NOT_INSTALLED = "not-installed"


@dataclass(frozen=True)
class SyncResult:
    """Where an update left the plugin, and the version installed, if any."""

    sync: Sync
    installed: str | None


def is_enabled(root: Path) -> bool:
    """
    Tell whether the project at *root* enables the plugin in its committed settings.

    Raises PluginError when `.claude/settings.json` exists but cannot be read, or is
    not a JSON object.
    """
    return PLUGIN in enabled_plugins(root)


def enabled_plugins(root: Path) -> list[str]:
    """
    List the plugins the project at *root* enables in its committed settings, by id.

    An id is `<plugin>@<marketplace>`, set to true under `enabledPlugins`; a project
    without `.claude/settings.json` enables none. Raises PluginError when the file
    exists but is not a JSON object.
    """
    enabled = _settings(root).get("enabledPlugins")
    if not isinstance(enabled, dict):
        return []
    return sorted(
        str(name)
        for name, on in cast("dict[str, object]", enabled).items()
        if on is True
    )


def declared_marketplaces(root: Path) -> dict[str, str]:
    """
    Map each marketplace the project at *root* declares to what `marketplace add` takes.

    Read from `extraKnownMarketplaces`: a GitHub source becomes its `owner/repo`, a git
    or URL source its URL, a directory its path; other kinds are left out. Raises
    PluginError when `.claude/settings.json` exists but is not a JSON object.
    """
    declared = _settings(root).get("extraKnownMarketplaces")
    if not isinstance(declared, dict):
        return {}
    sources = {
        str(name): _source_argument(entry)
        for name, entry in cast("dict[str, object]", declared).items()
    }
    return {name: source for name, source in sources.items() if source}


def _source_argument(entry: object) -> str:
    if not isinstance(entry, dict):
        return ""
    source = cast("dict[str, object]", entry).get("source")
    if not isinstance(source, dict):
        return ""
    fields = cast("dict[str, object]", source)
    match fields.get("source"):
        case "github":
            return str(fields.get("repo", ""))
        case "git" | "url":
            return str(fields.get("url", ""))
        case "directory":
            return str(fields.get("path", ""))
        case _:
            return ""


def _settings(root: Path) -> dict[str, object]:
    """Return the project's committed settings, {} without any; raise if invalid."""
    path = root / SETTINGS
    if not path.is_file():
        return {}
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PluginError(
            PluginFailureKind.UNREADABLE_SETTINGS,
            path=SETTINGS,
            output=str(error),
        ) from error
    if not isinstance(settings, dict):
        raise PluginError(PluginFailureKind.INVALID_SETTINGS, path=SETTINGS)
    return cast("dict[str, object]", settings)


def classify_sync(installed: str | None, version: str) -> SyncResult:
    """Decide where the plugin stands, from the installed and the adopted versions."""
    match installed:
        case None:
            return SyncResult(Sync.NOT_INSTALLED, None)
        case _ if installed == version:
            return SyncResult(Sync.CURRENT, installed)
        case _:
            return SyncResult(Sync.OTHER_VERSION, installed)


def with_project_plugins(
    settings: str | None,
    plugins: Sequence[str] = PROJECT_PLUGINS,
) -> str | None:
    """
    Return `.claude/settings.json` text enabling *plugins* and no RETIRED_PLUGINS.

    *settings* is the file's text, None when there is none; *plugins* is empty for a
    project without Python code, which only drops the retired. Returns None when it
    already does, or is not a JSON object, which only a person can fix. A retired
    plugin's entry is removed, not set to false: nothing is left to install. A plugin
    from common's marketplace brings the marketplace's declaration with it.
    """
    try:
        loaded: object = json.loads(settings) if settings is not None else {}
    except json.JSONDecodeError:
        return None
    if not isinstance(loaded, dict):
        return None
    document = cast("dict[str, object]", loaded)
    enabled = document.get("enabledPlugins", {})
    if not isinstance(enabled, dict):
        return None
    declared = document.get("extraKnownMarketplaces", {})
    if not isinstance(declared, dict):
        return None
    marketplaces = cast("dict[str, object]", declared)
    current = cast("dict[str, object]", enabled)
    missing = [name for name in plugins if current.get(name) is not True]
    retired = [name for name in RETIRED_PLUGINS if name in current]
    undeclared = any(name.endswith(f"@{MARKETPLACE}") for name in plugins) and (
        MARKETPLACE not in marketplaces
    )
    if not missing and not retired and not undeclared:
        return None
    document["enabledPlugins"] = {
        **{name: on for name, on in current.items() if name not in retired},
        **dict.fromkeys(missing, True),
    }
    if undeclared:
        document["extraKnownMarketplaces"] = {
            **marketplaces,
            MARKETPLACE: MARKETPLACE_SOURCE,
        }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"
