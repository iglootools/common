"""
The editor rules of ide.md: what VSCode installs, here and in the dev container.

`.vscode/settings.json` names extensions, as formatters; `.vscode/extensions.json`
recommends the ones to install; a dev container installs its own list, since it does
not offer the recommendations. A setting whose extension is missing does nothing,
silently, so each of those three must agree with the others.
"""

import re
from collections.abc import Mapping, Sequence
from typing import cast

from iglootools.projectsetup.rules import (
    DEVCONTAINER,
    VSCODE_SETTINGS,
    Project,
    SetupFinding,
    SetupRule,
)

FORMATTER = "editor.defaultFormatter"


def check_editor(project: Project) -> list[SetupFinding]:
    """Check the formatters are recommended, and the dev container installs those."""
    recommended = _strings(_mapping(project.vscode_extensions).get("recommendations"))
    return [
        *check_formatters(project, recommended),
        *check_devcontainer(project, recommended),
    ]


def formatters(settings: Mapping[str, object]) -> list[str]:
    """Return every extension *settings* names as a formatter, in any language block."""
    found: list[str] = []
    for key, value in settings.items():
        if key == FORMATTER and isinstance(value, str):
            found.append(value)
        elif isinstance(value, dict):
            found.extend(formatters(cast("Mapping[str, object]", value)))
    return list(dict.fromkeys(found))


def check_formatters(
    project: Project,
    recommended: Sequence[str],
) -> list[SetupFinding]:
    """Report a formatter `.vscode/settings.json` names that is not recommended."""
    if project.vscode_settings is None:
        return []
    wanted = {name.lower() for name in recommended}
    return [
        SetupFinding(
            VSCODE_SETTINGS,
            _line(project.vscode_settings_lines, name),
            SetupRule.FORMATTER_RECOMMENDED,
            name,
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
    return [
        *(
            SetupFinding(
                DEVCONTAINER,
                line,
                SetupRule.DEVCONTAINER_EXTENSIONS,
                f".vscode/extensions.json recommends {name}, which the dev container"
                " does not install",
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
