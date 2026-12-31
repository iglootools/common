"""
Carry a project's `pyproject.toml` from pyright to ty (python-tooling.md).

What moves mechanically moves: the dev dependency, and the `[tool.pyright]` table,
which becomes the `[tool.ty]` tables. The diagnostics ty reports in the code, and the
`# pyright: ignore` comments, are left to a person.

A `[tool.pyright]` holding a setting with no counterpart here is left as it is, and
stays a finding of the ty-config rule.
"""

import json
import re
import tomllib
from collections.abc import Mapping
from typing import cast

TY_REQUIREMENT = "ty>=1.4,<2.0"
_PYRIGHT_REQUIREMENT = re.compile(
    r'^(?P<indent>[ \t]*)"pyright(?:[^"\w-][^"]*)?"(?P<rest>,?[ \t]*(?:#.*)?)$',
    re.MULTILINE,
)
_HEADER = re.compile(r"^\s*\[")
_PYRIGHT_HEADER = "[tool.pyright]"

_SUPERSEDED = frozenset(
    {
        "typeCheckingMode",
        "reportUnnecessaryTypeIgnoreComment",
        "venvPath",
        "venv",
        "pythonVersion",
    },
)
"""pyright settings ty's own replace: its rules, its venv, requires-python's floor."""
_CARRIED = {"include": "include", "exclude": "exclude", "extraPaths": "extra-paths"}
"""pyright settings with a ty counterpart, by their ty name."""


def with_ty(pyproject: str) -> str | None:
    """
    Return *pyproject* with ty in pyright's place, or None when nothing changes.

    The dev dependency on pyright becomes one on ty, and `[tool.pyright]` the
    `[tool.ty]` tables, unless ty is configured already or pyright has a setting with
    no counterpart.
    """
    requirement = _PYRIGHT_REQUIREMENT.sub(
        rf'\g<indent>"{TY_REQUIREMENT}"\g<rest>',
        pyproject,
    )
    tool = cast("dict[str, object]", _loads(pyproject).get("tool", {}))
    settings = tool.get("pyright")
    configured = (
        _with_ty_tables(requirement, cast("dict[str, object]", settings))
        if isinstance(settings, dict) and "ty" not in tool
        else requirement
    )
    return configured if configured != pyproject else None


def _with_ty_tables(pyproject: str, settings: dict[str, object]) -> str:
    """Return *pyproject* with `[tool.pyright]` replaced, when every setting maps."""
    if any(key not in _SUPERSEDED and key not in _CARRIED for key in settings):
        return pyproject
    lines = pyproject.splitlines(keepends=True)
    start = next(
        (i for i, line in enumerate(lines) if line.strip() == _PYRIGHT_HEADER),
        None,
    )
    if start is None:
        return pyproject
    end = next(
        (i for i in range(start + 1, len(lines)) if _HEADER.match(lines[i])),
        len(lines),
    )
    while end > start + 1 and lines[end - 1].lstrip().startswith("#"):
        end -= 1  # a comment right above the next table belongs to it
    blank = "\n" if end < len(lines) else ""
    return "".join([*lines[:start], ty_tables(settings), blank, *lines[end:]])


def ty_tables(settings: dict[str, object]) -> str:
    """Return the `[tool.ty]` tables for pyright's *settings*, as python-tooling.md."""
    carried = {
        _CARRIED[key]: value for key, value in settings.items() if key in _CARRIED
    }
    source = {key: carried[key] for key in ("include", "exclude") if key in carried}
    paths = {key: carried[key] for key in ("extra-paths",) if key in carried}
    tables: list[tuple[str, dict[str, object]]] = [
        ("environment", {"python": ".venv", **paths}),
        *([("src", source)] if source else []),
        ("rules", {"all": "error"}),
        ("analysis", {"respect-type-ignore-comments": False}),
        ("terminal", {"error-on-warning": True}),
    ]
    heading = (
        "# Type-checked with ty, every rule an error (iglootools/common's\n"
        "# guidelines/project-setup/python-tooling.md › Type-check with ty).\n"
    )
    return heading + "\n".join(
        f"[tool.ty.{name}]\n"
        + "".join(f"{key} = {_toml(value)}\n" for key, value in values.items())
        for name, values in tables
    )


def _loads(pyproject: str) -> Mapping[str, object]:
    """Parse *pyproject*; {} when it is not TOML, which lint-setup reports instead."""
    try:
        return tomllib.loads(pyproject)
    except tomllib.TOMLDecodeError:
        return {}


def _toml(value: object) -> str:
    match value:
        case bool():
            return "true" if value else "false"
        case list():
            items = cast("list[object]", value)
            return "[" + ", ".join(_toml(item) for item in items) + "]"
        case _:
            return json.dumps(str(value))
