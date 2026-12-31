"""renovate.json, and the Renovate that validates it (dependency-automation.md)."""

import re
from collections.abc import Sequence
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddItem, ReplaceItem, SetValue
from iglootools.standards.setup.model import MISE_TOML, RENOVATE, Project, table
from iglootools.standards.setup.rules.values import line_of, mapping, strings

RENOVATE_TOOL = "npm:renovate"


RENOVATE_BUILDS = "re2"


def check_renovate_tool(project: Project) -> list[SetupFinding]:
    """Check that Renovate is pinned in mise with re2, where `renovate.json` is."""
    if RENOVATE.as_posix() not in project.tracked:
        return []
    pin = table(project.mise, "tools").get(RENOVATE_TOOL)
    pinned = ("tools", RENOVATE_TOOL)
    fix = (
        SetValue(pinned, {"version": pin, "allow_builds": [RENOVATE_BUILDS]})
        if isinstance(pin, str)
        else AddItem((*pinned, "allow_builds"), RENOVATE_BUILDS)
        if isinstance(pin, dict)
        else None
    )
    builds = strings(mapping(pin).get("allow_builds"))
    return (
        []
        if RENOVATE_BUILDS in builds
        else [
            SetupFinding(
                MISE_TOML,
                line_of(project.mise_lines, f'"{RENOVATE_TOOL}"'),
                SetupRule.RENOVATE_TOOL,
                RENOVATE_TOOL,
                expected=f'allow_builds = ["{RENOVATE_BUILDS}"]',
                fix=fix,
            ),
        ]
    )


RENOVATE_PRESET = "github>iglootools/common//renovate/{name}"


_COMMON_RELEASE = re.compile(
    r"^iglootools @ git\+https://github\.com/iglootools/common@v(?P<version>[\d.]+)$",
)


def check_renovate(project: Project) -> list[SetupFinding]:
    """
    Check that `renovate.json` extends the shared presets, pinned to a release.

    `base` in every project, `python` too in a Python project. Common extends its own
    presets at the branch it is on, so its are not pinned.
    """
    if project.renovate is None:
        return [SetupFinding(RENOVATE, 1, SetupRule.RENOVATE_PRESET, "renovate.json")]
    extends = cast("list[str]", project.renovate.get("extends", []))
    wanted = ["base", "python"] if project.is_python else ["base"]
    return [
        finding
        for name in wanted
        for finding in _preset_findings(
            RENOVATE_PRESET.format(name=name),
            extends,
            pinned=not project.is_common,
            release=_common_release(project),
        )
    ]


def _common_release(project: Project) -> str | None:
    """Return the release of common the dev dependencies pin, None without one."""
    group = table(project.pyproject, "dependency-groups").get("dev", [])
    return next(
        (
            match["version"]
            for entry in cast("list[object]", group)
            if (match := _COMMON_RELEASE.match(str(entry))) is not None
        ),
        None,
    )


def _preset_findings(
    preset: str,
    extends: Sequence[str],
    *,
    pinned: bool,
    release: str | None,
) -> list[SetupFinding]:
    found = [entry for entry in extends if entry.split("#")[0] == preset]
    wanted = (
        preset
        if not pinned
        else f"{preset}#v{release}"
        if release is not None
        else None
    )
    if not found:
        return [
            SetupFinding(
                RENOVATE,
                1,
                SetupRule.RENOVATE_PRESET,
                preset,
                fix=AddItem(("extends",), wanted) if wanted is not None else None,
            ),
        ]
    if not pinned or any("#v" in entry for entry in found):
        return []
    return [
        SetupFinding(
            RENOVATE,
            1,
            SetupRule.RENOVATE_PRESET,
            found[0],
            expected=f"{preset}#v<version>",
            fix=ReplaceItem(("extends",), found[0], wanted)
            if wanted is not None
            else None,
        ),
    ]
