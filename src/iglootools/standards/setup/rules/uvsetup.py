"""The rules on how uv finds the interpreter and mise installs with it."""

import re
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import (
    SetValue,
)
from iglootools.standards.setup.lookup import task_commands, task_line
from iglootools.standards.setup.model import (
    MISE_TOML,
    Project,
    table,
)

UV_ENVIRONMENT = {
    "UV_PYTHON": "{{ tools.python.path }}",
    "UV_PYTHON_DOWNLOADS": "never",
    "UV_PYTHON_PREFERENCE": "only-system",
}
"""What pins uv to mise's interpreter (python-tooling.md)."""


POSTINSTALL = "mise deps install"
"""What `[hooks] postinstall` runs, so `mise install` creates .venv."""


def mise_line(project: Project, key: str) -> int:
    """Return the line of `mise.toml` setting *key*, or 1."""
    pattern = re.compile(rf"^\s*\"?{re.escape(key)}\"?\s*=")
    return next(
        (
            number
            for number, line in enumerate(project.mise_lines, start=1)
            if pattern.match(line)
        ),
        1,
    )


def check_uv(project: Project) -> list[SetupFinding]:
    """Check uv's interpreter, `[deps.uv]`, and the install and reinstall tasks."""
    return [
        *check_uv_interpreter(project),
        *check_deps_uv(project),
        *(check_install_tasks(project) if project.is_python else []),
    ]


def check_uv_interpreter(project: Project) -> list[SetupFinding]:
    """Check that `[env]` pins uv to mise's interpreter, by its absolute path."""
    env = table(project.mise, "env")
    return [
        SetupFinding(
            MISE_TOML,
            mise_line(project, key),
            SetupRule.UV_INTERPRETER,
            key,
            expected=wanted,
            fix=SetValue(
                ("env", key),
                {"value": wanted, "tools": True} if "{{" in wanted else wanted,
            ),
        )
        for key, wanted in UV_ENVIRONMENT.items()
        if _env_value(env.get(key)) != wanted
    ]


def _env_value(entry: object) -> object:
    """Return the value of an `[env]` *entry*, given alone or in a table."""
    return (
        cast("dict[str, object]", entry).get("value")
        if isinstance(entry, dict)
        else entry
    )


def check_deps_uv(project: Project) -> list[SetupFinding]:
    """Check that `[deps.uv]` installs the environment and mise only sources it."""
    settings = table(project.mise, "settings")
    python = table(project.mise, "settings", "python")
    wanted = (
        (("settings",), "experimental", settings.get("experimental"), True),
        (("settings",), "python.uv_venv_auto", python.get("uv_venv_auto"), "source"),
        (("deps", "uv"), "auto", table(project.mise, "deps", "uv").get("auto"), True),
    )
    venv = "_" in table(project.mise, "env") and "python" in table(
        project.mise,
        "env",
        "_",
    )
    postinstall = table(project.mise, "hooks").get("postinstall")
    return [
        *(
            SetupFinding(
                MISE_TOML,
                mise_line(project, key),
                SetupRule.DEPS_UV,
                key,
                expected=str(right).lower() if isinstance(right, bool) else right,
                fix=SetValue((*parent, *key.split(".")), right),
            )
            for parent, key, value, right in wanted
            if value != right
        ),
        *(
            [SetupFinding(MISE_TOML, mise_line(project, "_"), SetupRule.DEPS_UV, "_")]
            if venv
            else []
        ),
        *(
            []
            if _runs(postinstall, POSTINSTALL)
            else [
                SetupFinding(
                    MISE_TOML,
                    mise_line(project, "postinstall"),
                    SetupRule.DEPS_UV,
                    "hooks.postinstall",
                    expected=POSTINSTALL,
                    # A hook that runs something else already is the project's to merge.
                    fix=SetValue(("hooks", "postinstall"), POSTINSTALL)
                    if postinstall is None
                    else None,
                ),
            ]
        ),
    ]


def _runs(hook: object, command: str) -> bool:
    """Return whether a mise *hook*, a command or a list of them, runs *command*."""
    match hook:
        case str():
            return command in hook
        case list():
            return any(_runs(entry, command) for entry in cast("list[object]", hook))
        case dict():
            return _runs(cast("dict[str, object]", hook).get("run"), command)
        case _:
            return False


def check_install_tasks(project: Project) -> list[SetupFinding]:
    """Check that install and reinstall run over `mise deps`, not `uv sync`."""
    wanted = (
        ("install", "mise deps install"),
        ("reinstall", "iglootools repo python reinstall"),
    )
    return [
        SetupFinding(
            MISE_TOML,
            task_line(project, name),
            SetupRule.INSTALL_TASKS,
            name,
            expected=command,
        )
        for name, command in wanted
        if name in project.tasks
        and not any(command in line for line in task_commands(project.tasks[name]))
    ]
