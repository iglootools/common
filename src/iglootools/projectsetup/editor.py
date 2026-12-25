"""
The editor rules of ide.md: what VSCode installs, here and in the dev container.

`.vscode/settings.json` names extensions, as formatters; `.vscode/extensions.json`
recommends the ones to install; a dev container installs its own list, since it does
not offer the recommendations. A setting whose extension is missing does nothing,
silently, so each of those three must agree with the others.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import cast

from iglootools import jsonc
from iglootools.kebab import kebab
from iglootools.projectsetup.fixes import (
    AddItem,
    Fix,
    Recommend,
    RemoveItem,
    ReplaceItem,
    SetValue,
    SyncExtensions,
)
from iglootools.projectsetup.rules import (
    DEVCONTAINER,
    DPRINT,
    RUMDL,
    VSCODE_EXTENSIONS,
    VSCODE_SETTINGS,
    Project,
    SetupFinding,
    SetupRule,
)

FORMATTER = "editor.defaultFormatter"
FORMAT_ON_SAVE = "editor.formatOnSave"
MISE_CONFIGURES = "mise.configureExtensionsAutomatically"
TY_EXTENSION = "astral-sh.ty"
PYLANCE = "ms-python.vscode-pylance"
LANGUAGE_SERVER = "python.languageServer"
NO_LANGUAGE_SERVER = "None"
"""The Python extension's own language server, turned off for ty's (ide.md)."""

RECOMMENDATIONS = ("recommendations",)
"""Where `.vscode/extensions.json` lists the extensions it recommends."""

MISE_EXTENSION = "hverlin.mise-vscode"
TOML_EXTENSION = "tombi-toml.tombi"
DPRINT_EXTENSION = "dprint.dprint"
RUMDL_EXTENSION = "rvben.rumdl"
RUFF_EXTENSION = "charliermarsh.ruff"
DPRINT_LANGUAGES = ("json", "jsonc", "toml", "yaml")
"""The languages whose files dprint formats in every project (formatting.md)."""


def check_editor(project: Project) -> list[SetupFinding]:
    """Check the formatters are recommended, and the dev container installs those."""
    recommended = _strings(_mapping(project.vscode_extensions).get("recommendations"))
    return [
        *check_formatters(project, recommended),
        *check_devcontainer(project, recommended),
        *check_mise_settings(project),
        *check_recommended(project, recommended),
        *check_format_on_save(project),
        *check_type_checker(project, recommended),
    ]


def check_type_checker(
    project: Project,
    recommended: Sequence[str],
) -> list[SetupFinding]:
    """
    Report a Python project's VSCode set up for Pylance rather than ty.

    `.vscode/extensions.json` recommends ty's extension and not Pylance, and
    `.vscode/settings.json` turns the Python extension's language server off, so one
    server, the one CI agrees with, reports the types. Each file is checked when the
    project has it.
    """
    if not project.is_python:
        return []
    wanted = {name.lower() for name in recommended}
    extensions = project.vscode_extensions is not None
    settings = project.vscode_settings is not None
    server = _mapping(project.vscode_settings).get(LANGUAGE_SERVER)
    pylance = next((name for name in recommended if name.lower() == PYLANCE), None)
    return [
        *(
            [
                SetupFinding(
                    VSCODE_EXTENSIONS,
                    1,
                    SetupRule.TY_EXTENSION,
                    f"does not recommend {TY_EXTENSION}",
                    fix=_ty_for(pylance),
                ),
            ]
            if extensions and TY_EXTENSION not in wanted
            else []
        ),
        *(
            [
                SetupFinding(
                    VSCODE_EXTENSIONS,
                    _line(project.vscode_extensions_lines, PYLANCE),
                    SetupRule.TY_EXTENSION,
                    f"recommends {PYLANCE}",
                    fix=RemoveItem(RECOMMENDATIONS, pylance)
                    if TY_EXTENSION in wanted
                    else _ty_for(pylance),
                ),
            ]
            if extensions and pylance is not None
            else []
        ),
        *(
            [
                SetupFinding(
                    VSCODE_SETTINGS,
                    _line(project.vscode_settings_lines, LANGUAGE_SERVER),
                    SetupRule.TY_EXTENSION,
                    f"sets {LANGUAGE_SERVER} to {json.dumps(server)}, not"
                    f" {json.dumps(NO_LANGUAGE_SERVER)}",
                    fix=SetValue((LANGUAGE_SERVER,), NO_LANGUAGE_SERVER),
                ),
            ]
            if settings and server != NO_LANGUAGE_SERVER
            else []
        ),
    ]


def _ty_for(pylance: str | None) -> Fix:
    """Return the fix recommending ty's extension, in *pylance*'s place if there."""
    return (
        AddItem(RECOMMENDATIONS, TY_EXTENSION)
        if pylance is None
        else ReplaceItem(RECOMMENDATIONS, pylance, TY_EXTENSION)
    )


def wanted_extensions(project: Project) -> list[str]:
    """
    Return the extensions the project's tools need recommended (ide.md).

    The Python extensions are left to the Python rules.
    """
    return [
        *([MISE_EXTENSION] if project.mise else []),
        TOML_EXTENSION,
        *([DPRINT_EXTENSION] if DPRINT.as_posix() in project.tracked else []),
        *([RUMDL_EXTENSION] if RUMDL.as_posix() in project.tracked else []),
        *([RUFF_EXTENSION] if project.is_python else []),
    ]


def check_recommended(
    project: Project,
    recommended: Sequence[str],
) -> list[SetupFinding]:
    """Report an extension the project's tools need that is not recommended."""
    if project.vscode_extensions is None:
        return []
    have = {name.lower() for name in recommended}
    return [
        SetupFinding(
            VSCODE_EXTENSIONS,
            1,
            SetupRule.EXTENSION_RECOMMENDED,
            name,
            fix=AddItem(RECOMMENDATIONS, name),
        )
        for name in wanted_extensions(project)
        if name.lower() not in have
    ]


def wanted_formatters(project: Project) -> dict[str, str]:
    """Return, by language, the formatter the `fmt` task runs on its files."""
    dockerfiles = any(
        PurePosixPath(path).name.startswith("Dockerfile") for path in project.tracked
    )
    dprint = DPRINT.as_posix() in project.tracked
    return {
        **(dict.fromkeys(DPRINT_LANGUAGES, DPRINT_EXTENSION) if dprint else {}),
        **({"dockerfile": DPRINT_EXTENSION} if dprint and dockerfiles else {}),
        **(
            {"markdown": RUMDL_EXTENSION} if RUMDL.as_posix() in project.tracked else {}
        ),
        **({"python": RUFF_EXTENSION} if project.is_python else {}),
    }


def check_format_on_save(project: Project) -> list[SetupFinding]:
    """
    Report a language the editor does not format on save with the task's formatter.

    A language block's setting wins over the window's, as in VSCode.
    """
    if project.vscode_settings is None:
        return []
    settings = _mapping(project.vscode_settings)
    lines = project.vscode_settings_lines
    return [
        SetupFinding(
            VSCODE_SETTINGS,
            _line(lines, f'"[{language}]"'),
            SetupRule.FORMAT_ON_SAVE,
            f"[{language}] {setting}",
            expected=json.dumps(expected),
            fix=SetValue((f"[{language}]", setting), expected),
        )
        for language, extension in wanted_formatters(project).items()
        for setting, expected in _wrong_formatting(settings, language, extension)
    ]


def _wrong_formatting(
    settings: Mapping[str, object],
    language: str,
    extension: str,
) -> list[tuple[str, str | bool]]:
    """Return the settings that keep *language* from *extension*, and their values."""
    block = _mapping(settings.get(f"[{language}]"))
    formatter = block.get(FORMATTER, settings.get(FORMATTER))
    on_save = block.get(FORMAT_ON_SAVE, settings.get(FORMAT_ON_SAVE))
    formats = isinstance(formatter, str) and formatter.lower() == extension.lower()
    return [
        *([] if formats else [(FORMATTER, extension)]),
        *([] if on_save is True else [(FORMAT_ON_SAVE, True)]),
    ]


def check_mise_settings(project: Project) -> list[SetupFinding]:
    """Report a `.vscode/settings.json` that lets mise-vscode write to it."""
    if project.vscode_settings is None or not project.mise:
        return []
    configures = _mapping(project.vscode_settings).get(MISE_CONFIGURES)
    return (
        []
        if configures is False
        else [
            SetupFinding(
                VSCODE_SETTINGS,
                _line(project.vscode_settings_lines, MISE_CONFIGURES),
                SetupRule.MISE_WRITES_SETTINGS,
                MISE_CONFIGURES,
                expected="false",
                fix=SetValue((MISE_CONFIGURES,), value=False),
            ),
        ]
    )


def formatters(settings: Mapping[str, object]) -> list[str]:
    """Return every extension *settings* names as a formatter, in any language block."""
    return list(
        dict.fromkeys(
            extension
            for key, value in settings.items()
            for extension in _formatters_of(key, value)
        ),
    )


def _formatters_of(key: str, value: object) -> list[str]:
    match value:
        case str() if key == FORMATTER:
            return [value]
        case dict():
            return formatters(cast("Mapping[str, object]", value))
        case _:
            return []


def check_formatters(
    project: Project,
    recommended: Sequence[str],
) -> list[SetupFinding]:
    """Report a formatter `.vscode/settings.json` names that is not recommended."""
    if project.vscode_settings is None:
        return []
    wanted = {name.lower() for name in recommended}
    # Setting the right formatter may drop the one named here, so that comes first, and
    # what is still named once it is done is recommended on the next pass.
    settled = not check_format_on_save(project)
    return [
        SetupFinding(
            VSCODE_SETTINGS,
            _line(project.vscode_settings_lines, name),
            SetupRule.FORMATTER_RECOMMENDED,
            name,
            fix=Recommend(name) if settled else None,
        )
        for name in formatters(_mapping(project.vscode_settings))
        if name.lower() not in wanted
    ]


def check_devcontainer(
    project: Project,
    recommended: Sequence[str],
) -> list[SetupFinding]:
    """
    Report a dev container installing other extensions than those recommended.

    And one that sets VSCode settings of its own: the container opens the workspace,
    so `.vscode/settings.json` applies there already, and a second copy drifts.
    """
    if project.devcontainer is None:
        return []
    vscode = _mapping(
        _mapping(_mapping(project.devcontainer).get("customizations")).get("vscode"),
    )
    installed = _strings(vscode.get("extensions"))
    lines = project.devcontainer_lines
    line = _line(lines, '"extensions"')
    have = {name.lower() for name in installed}
    want = {name.lower() for name in recommended}
    # Without the recommendations, there is nothing to match: the list is all there is.
    fix = (
        SyncExtensions(tuple(recommended))
        if project.vscode_extensions is not None
        else None
    )
    return [
        *(
            SetupFinding(
                DEVCONTAINER,
                line,
                SetupRule.DEVCONTAINER_EXTENSIONS,
                f".vscode/extensions.json recommends {name}, which the dev container"
                " does not install",
                fix=fix,
            )
            for name in recommended
            if name.lower() not in have
        ),
        *(
            SetupFinding(
                DEVCONTAINER,
                _line(lines, name),
                SetupRule.DEVCONTAINER_EXTENSIONS,
                f"the dev container installs {name}, which .vscode/extensions.json"
                " does not recommend",
                fix=fix,
            )
            for name in installed
            if name.lower() not in want
        ),
        *(
            [
                SetupFinding(
                    DEVCONTAINER,
                    _line(lines, '"settings"'),
                    SetupRule.DEVCONTAINER_SETTINGS,
                    "customizations.vscode.settings",
                ),
            ]
            if "settings" in vscode
            else []
        ),
    ]


def _mapping(value: object) -> Mapping[str, object]:
    return cast("Mapping[str, object]", value) if isinstance(value, dict) else {}


def _strings(value: object) -> list[str]:
    items = cast("list[object]", value) if isinstance(value, list) else []
    return [item for item in items if isinstance(item, str)]


def _line(lines: Sequence[str], text: str) -> int:
    """Return the first line (1-based) holding *text*, or 1."""
    pattern = re.compile(re.escape(text), re.IGNORECASE)
    return next(
        (number for number, line in enumerate(lines, start=1) if pattern.search(line)),
        1,
    )


_VSCODE_BLOCK = re.compile(r'"vscode"\s*:\s*\{')
_EXTENSIONS_KEY = re.compile(r'"extensions"\s*:\s*\[')
_ITEM_LINE = re.compile(
    r'^(?P<indent>\s*)(?P<item>"(?:[^"\\]|\\.)*")\s*(?P<comma>,?)(?P<rest>.*)$',
)
_OPEN_AND_CLOSE = 2
"""The lines a list held one entry per line takes besides its entries: `[` and `]`."""
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_TOKEN = re.compile(
    r"""
    //[^\n]*                     # a line comment
    | /\*(?s:.*?)(?:\*/|\Z)      # a block comment, to the end when left open
    | "(?:[^"\\]|\\.)*"          # a string
    | "(?s:.*)                   # a string left open
    """,
    re.VERBOSE,
)
"""What a bracket or a comma may sit in without being JSON's own."""

_SILENCED = re.compile(
    rf"//\s*iglootools:\s*ignore={kebab(SetupRule.DEVCONTAINER_EXTENSIONS)}\s+\S",
)


def recommendations(extensions: str) -> list[str]:
    """Return what `.vscode/extensions.json`, as text, recommends."""
    try:
        loaded = jsonc.loads(extensions)
    except ValueError:
        return []
    return _strings(_mapping(loaded).get("recommendations"))


def with_extensions(devcontainer: str, recommended: Sequence[str]) -> str | None:
    """
    Return *devcontainer* installing exactly *recommended*, its comments kept.

    Edits `customizations.vscode.extensions` in place: a missing recommendation is
    added after the last entry, an extension nobody recommends is removed, unless a
    reasoned ignore comment keeps it, and each kept entry keeps its own comments.
    Returns None when the list is right already, or when the file has no such list,
    which lint-setup reports for a person to add.
    """
    span = _extensions_span(devcontainer)
    if span is None:
        return None
    start, end = span
    body = devcontainer[start:end]
    entries, trailing = _entries(body)
    if entries is None:
        return _inline(devcontainer, span, body, recommended)
    wanted = {name.lower() for name in recommended}
    kept = [
        entry for entry in entries if entry.name.lower() in wanted or entry.silenced
    ]
    have = {entry.name.lower() for entry in kept}
    indent = entries[0].indent if entries else _indent_inside(devcontainer, end)
    added = [
        _Entry(name, (), indent, "", silenced=False)
        for name in recommended
        if name.lower() not in have
    ]
    if not added and len(kept) == len(entries):
        return None
    final = [*kept, *added]
    trailing_comma = bool(entries) and bool(entries[-1].comma)
    lines = [
        line
        for index, entry in enumerate(final)
        for line in entry.render(
            comma=index < len(final) - 1 or trailing_comma,
        )
    ]
    closing = body[body.rfind("\n") + 1 :] if "\n" in body else ""
    rebuilt = "\n" + "\n".join([*lines, *trailing]) + "\n" + closing
    return devcontainer[:start] + rebuilt + devcontainer[end:]


@dataclass(frozen=True)
class _Entry:
    """One extension of the list: its name, its comments above, its own line's parts."""

    name: str
    comments: tuple[str, ...]
    indent: str
    rest: str
    silenced: bool
    comma: str = ""

    def render(self, *, comma: bool) -> list[str]:
        """Return the entry's lines, its own ending with a comma when *comma*."""
        separator = "," if comma else ""
        line = f"{self.indent}{json.dumps(self.name)}{separator}{self.rest}"
        return [*self.comments, line]


def _extensions_span(text: str) -> tuple[int, int] | None:
    """Return where the vscode extensions array's content starts and its `]` is."""
    uncommented = _blanked(text, strings=False)
    block = _VSCODE_BLOCK.search(uncommented)
    if block is None:
        return None
    key = _EXTENSIONS_KEY.search(uncommented, block.end())
    if key is None:
        return None
    bare = _blanked(text, strings=True)
    depth = 0
    for index in range(key.end() - 1, len(bare)):
        char = bare[index]
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return key.end(), index
    return None


def _blanked(text: str, *, strings: bool) -> str:
    """
    Return *text* with its comments blanked, offsets kept.

    With *strings*, the insides of strings are blanked too, so a bracket in one is not
    counted.
    """

    def blank(token: re.Match[str]) -> str:
        found = token[0]
        if found.startswith("/"):
            return re.sub(r"[^\n]", " ", found)
        return '"' + " " * (len(found) - 2) + '"' if strings else found

    return _TOKEN.sub(blank, text)


def _entries(body: str) -> tuple[list[_Entry] | None, list[str]]:
    """
    Split the array's content into entries, one per line, with the comments above each.

    Returns None for the entries when the list does not hold one entry per line, as an
    inline `["a", "b"]` does; then the comment lines after the last entry.
    """
    lines = body.split("\n")
    if len(lines) < _OPEN_AND_CLOSE or lines[0].strip() or lines[-1].strip():
        return None, []
    entries: list[_Entry] = []
    pending: list[str] = []
    for line in lines[1:-1]:
        match = _ITEM_LINE.match(line)
        if match is None:
            if _STRING.search(jsonc.strip(line)):
                return None, []
            pending.append(line)
            continue
        if _STRING.search(jsonc.strip(match["rest"])):
            return None, []
        name = json.loads(match["item"])
        comments = tuple(pending)
        entries.append(
            _Entry(
                name,
                comments,
                match["indent"],
                match["rest"],
                silenced=any(_SILENCED.search(text) for text in (*comments, line)),
                comma=match["comma"],
            ),
        )
        pending = []
    return entries, pending


def _inline(
    text: str,
    span: tuple[int, int],
    body: str,
    recommended: Sequence[str],
) -> str | None:
    """Rewrite a list not held one entry per line as an inline list."""
    try:
        current = _strings(jsonc.loads("[" + body + "]"))
    except ValueError:
        return None
    if sorted(n.lower() for n in current) == sorted(n.lower() for n in recommended):
        return None
    start, end = span
    return text[:start] + ", ".join(map(json.dumps, recommended)) + text[end:]


def _indent_inside(text: str, end: int) -> str:
    """Return the indent of the line closing the list, one level deeper."""
    line = text[text.rfind("\n", 0, end) + 1 : end]
    return line[: len(line) - len(line.lstrip())] + "  "
