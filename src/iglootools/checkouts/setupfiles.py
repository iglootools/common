"""Render the files that set the workspace up as a project."""

import json
import re
from textwrap import dedent
from typing import cast

from iglootools.checkouts.toolchain import Toolchain
from iglootools.commonpins import commonreleases
from iglootools.tools.claude.plugin import MARKETPLACE, PLUGIN, PROJECT_PLUGINS

HEADER = (
    "# Written by `iglootools workspace checkouts sync` for the newest release of\n"
    "# iglootools/common, and rewritten for the next: edits here are lost.\n"
)


_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


class UnrenderableValueError(TypeError):
    """A value of common's `mise.toml` the workspace file cannot write as TOML."""

    def __init__(self, value: object) -> None:
        """Build the error from the value."""
        super().__init__(f"no TOML form for {type(value).__name__} {value!r}")
        self.value = value


def render_mise_config(toolchain: Toolchain) -> str:
    """
    Return the workspace's `mise.toml`: each inherited entry under its table.

    A key below the table is written dotted (`python.uv_venv_auto = "source"`), which
    TOML reads as the nested table common's file declares.
    """
    tables = dict.fromkeys(path[0] for path, _ in toolchain.mise)
    sections = [
        "\n".join(
            [
                f"[{table}]",
                *(
                    f"{'.'.join(map(_key, path[1:]))} = {_value(value)}"
                    for path, value in toolchain.mise
                    if path[0] == table
                ),
            ],
        )
        for table in tables
    ]
    return (
        HEADER
        + "# Taken from common's mise.toml. mise applies this file in every project\n"
        + "# below it as well, so it holds only what each project sets alike.\n\n"
        + "\n\n".join(sections)
        + "\n"
    )


def _key(key: str) -> str:
    return key if _BARE_KEY.fullmatch(key) else json.dumps(key)


def _value(value: object) -> str:
    """Return *value* as TOML: a string, boolean, number, list or inline table."""
    match value:
        case bool():
            return "true" if value else "false"
        case str():
            return json.dumps(value)
        case int() | float():
            return str(value)
        case list():
            return (
                "["
                + ", ".join(_value(item) for item in cast("list[object]", value))
                + "]"
            )
        case dict():
            pairs = cast("dict[str, object]", value).items()
            return "{ " + ", ".join(f"{_key(k)} = {_value(v)}" for k, v in pairs) + " }"
        case _:
            raise UnrenderableValueError(value)


def render_pyproject(toolchain: Toolchain) -> str:
    """Return the workspace's `pyproject.toml` for *toolchain*."""
    return HEADER + dedent(f"""\
        # The iglootools command, for running it in the workspace.

        [project]
        name = "iglootools-workspace"
        version = "0"
        requires-python = "{toolchain.requires_python}"

        [dependency-groups]
        dev = [
          "iglootools @ git+https://github.com/{commonreleases.COMMON.slug}@{toolchain.version.tag}",
        ]

        [tool.uv]
        package = false
        """)


def render_claude_settings() -> str:
    """
    Return the workspace's `.claude/settings.json`, as each project declares it.

    The iglootools plugin with the marketplace it comes from, and PROJECT_PLUGINS,
    since the workspace has a `pyproject.toml`
    (guidelines/project-setup/claude-code.md). JSON holds no comment, so the file
    does not say that sync rewrites it.
    """
    settings = {
        "extraKnownMarketplaces": {
            MARKETPLACE: {
                "source": {"source": "github", "repo": commonreleases.COMMON.slug},
            },
        },
        "enabledPlugins": dict.fromkeys(sorted([PLUGIN, *PROJECT_PLUGINS]), True),
    }
    return json.dumps(settings, indent=2) + "\n"
