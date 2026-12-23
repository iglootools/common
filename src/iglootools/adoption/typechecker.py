"""
Carry a project's type checker from pyright to ty, when it adopts a release.

What moves mechanically moves in the adopt pull request: the dev dependency, the
`[tool.pyright]` table, which becomes the `[tool.ty]` tables python-tooling.md asks
for, and a Python project's VSCode files, which recommend ty's extension instead of
Pylance and turn the Python extension's language server off (ide.md). The diagnostics
ty reports in the code, and the `# pyright: ignore` comments, are left to a person.

A `[tool.pyright]` holding a setting with no counterpart here is left as it is, and
lint-setup's ty-config rule reports it.
"""

import json
import re
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast

from iglootools.adoption.callers import Addition, AdditionKind
from iglootools.projectsetup.editor import (
    LANGUAGE_SERVER,
    NO_LANGUAGE_SERVER,
    PYLANCE,
    TY_EXTENSION,
)
from iglootools.projectsetup.rules import (
    PYPROJECT,
    VSCODE_EXTENSIONS,
    VSCODE_SETTINGS,
)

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

type Rewrite = Callable[[str], str | None]


def migrate(root: Path, texts: dict[Path, str]) -> dict[Path, Addition]:
    """
    Return the files of *root* that move from pyright to ty, rewritten.

    *texts* holds the files adopting already rewrites, by absolute path. Returns
    nothing for a file with nothing left to move.
    """
    pyproject = _current(root / PYPROJECT, texts)
    if pyproject is None:
        return {}
    python = "build-system" in _loads(pyproject)
    rewritten = {
        root / PYPROJECT: with_ty(pyproject),
        **(
            {
                root / VSCODE_EXTENSIONS: _apply(
                    with_ty_extension,
                    _current(root / VSCODE_EXTENSIONS, texts),
                ),
                root / VSCODE_SETTINGS: _apply(
                    without_language_server,
                    _current(root / VSCODE_SETTINGS, texts),
                ),
            }
            if python
            else {}
        ),
    }
    return {
        path: Addition(text, AdditionKind.TYPE_CHECKER)
        for path, text in rewritten.items()
        if text is not None
    }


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


def with_ty_extension(extensions: str) -> str | None:
    """
    Return `.vscode/extensions.json` recommending ty's extension in Pylance's place.

    None when it does not recommend Pylance, or recommends ty's extension already:
    lint-setup's ty-extension rule then reports what is left.
    """
    pylance = f'"{PYLANCE}"'
    if pylance not in extensions or f'"{TY_EXTENSION}"' in extensions:
        return None
    return extensions.replace(pylance, f'"{TY_EXTENSION}"')


def without_language_server(settings: str) -> str | None:
    """
    Return `.vscode/settings.json` turning the Python extension's server off.

    The setting goes under the interpreter's, when that line ends in a comma, and at
    the top otherwise. None when the file sets it already, to any value.
    """
    if f'"{LANGUAGE_SERVER}"' in settings:
        return None
    lines = settings.splitlines(keepends=True)
    anchor = next(
        (
            i
            for i, line in enumerate(lines)
            if '"python.defaultInterpreterPath"' in line and line.rstrip().endswith(",")
        ),
        None,
    )
    opening = next((i for i, line in enumerate(lines) if line.strip() == "{"), None)
    after = anchor if anchor is not None else opening
    if after is None:
        return None
    line = lines[after]
    indent = line[: len(line) - len(line.lstrip())] if anchor is not None else "  "
    entry = (
        f"{indent}// ty's extension serves Python: the Python extension's own server"
        f" stays off.\n{indent}{json.dumps(LANGUAGE_SERVER)}:"
        f" {json.dumps(NO_LANGUAGE_SERVER)},\n"
    )
    return "".join([*lines[: after + 1], entry, *lines[after + 1 :]])


def _apply(rewrite: Rewrite, text: str | None) -> str | None:
    return rewrite(text) if text is not None else None


def _current(path: Path, texts: dict[Path, str]) -> str | None:
    if path in texts:
        return texts[path]
    return path.read_text(encoding="utf-8") if path.is_file() else None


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
