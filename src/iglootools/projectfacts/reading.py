"""Read values of `[tool.iglootools]`, refusing one of the wrong shape."""

import re
from pathlib import Path
from typing import Any, TypeIs, cast

from iglootools.projectfacts.errors import ProjectError, ProjectErrorKind
from iglootools.projectfacts.keyproblems import KeyProblemKind, find_key_problems


def read_iglootools_table(tool: dict[str, Any], path: Path) -> dict[str, Any]:
    """
    Return `[tool.iglootools]`, empty when the file has none.

    Raises ProjectError(UNKNOWN_SETTING) for a key no setting has, which would
    otherwise be ignored without a word, and ProjectError(INVALID_SETTING) for a value
    where settings need a table.
    """
    table: dict[str, Any] = tool.get("iglootools", {})
    problems = find_key_problems(table)
    if not problems:
        return table
    else:
        raise ProjectError(_error_kind(problems[0].kind), path, problems[0].key)


def _error_kind(kind: KeyProblemKind) -> ProjectErrorKind:
    match kind:
        case KeyProblemKind.UNKNOWN:
            return ProjectErrorKind.UNKNOWN_SETTING
        case KeyProblemKind.NOT_A_TABLE:
            return ProjectErrorKind.INVALID_SETTING


def read_string[D: str | None](
    table: dict[str, Any],
    key: str,
    path: Path,
    default: D,
) -> str | D:
    """Return the string at *key*, or *default*."""
    match table.get(key, default):
        case str(value) if value:
            return value
        case None if default is None:
            return default
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)


def read_boolean(table: dict[str, Any], key: str, path: Path) -> bool:
    """Return the boolean at *key*, False without one."""
    match table.get(key, False):
        case bool(value):
            return value
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)


def read_count(
    table: dict[str, Any],
    key: str,
    path: Path,
    default: int,
    most: int,
) -> int:
    """Return the whole number at *key*, which must be from 1 to *most*."""
    match table.get(key, default):
        case bool():
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)
        case int(value) if 1 <= value <= most:
            return value
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)


def _is_strings(value: object) -> TypeIs[list[str]]:
    return isinstance(value, list) and all(
        isinstance(item, str) for item in cast("list[object]", value)
    )


def read_globs(table: dict[str, Any], key: str, path: Path) -> tuple[str, ...]:
    """
    Return the non-empty list of globs at *key*.

    The shared link checker takes them as one string, separated by spaces, and quotes
    each one: a glob holding a space or a quote, or no glob at all, is an error.
    """
    globs = read_strings(table, key, path)
    if not globs or any(re.search(r"[\s'\"]", glob) or not glob for glob in globs):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)
    return globs


def read_strings(table: dict[str, Any], key: str, path: Path) -> tuple[str, ...]:
    """Return the strings at *key*, none without one."""
    match table.get(key, []):
        case values if _is_strings(values):
            return tuple(values)
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)
