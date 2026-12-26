"""
The rules about how a project installs and runs its tools, and what it ships.

How uv finds the interpreter and mise installs the environment, the tasks over them,
the test runner's parallelism, the formatters, the version and the package's contents
(python-tooling.md, formatting.md); the git variables a test suite clears; and the
files a project keeps out of its repository (repository.md, cli-demo.md) or pins
(iglootools-cli.md).
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from iglootools.projectsetup.fixes import (
    AddItem,
    AddLine,
    AddUvUpdates,
    DisableVersionUpdates,
    SetValue,
)
from iglootools.projectsetup.rules import (
    DEPENDABOT,
    GITIGNORE,
    MISE_TOML,
    PYPROJECT,
    Project,
    SetupFinding,
    SetupRule,
    pyproject_line,
    table,
    task_commands,
    task_line,
)

UV_ENVIRONMENT = {
    "UV_PYTHON": "{{ tools.python.path }}",
    "UV_PYTHON_DOWNLOADS": "never",
    "UV_PYTHON_PREFERENCE": "only-system",
}
"""What pins uv to mise's interpreter (python-tooling.md)."""

FORMATTERS = ("dprint", "rumdl")
"""The formatters every project pins in `[tools]` (formatting.md)."""

DYNAMIC_VERSIONING = "uv-dynamic-versioning"
IGLOOTOOLS_PIN = "iglootools @ git+https://github.com/iglootools/common@v"
COMMUNITY_FILES = ("CODE_OF_CONDUCT.md", "SECURITY.md")
"""The files the organization's `.github` repository holds for every repository."""

ORGANIZATION_REPOSITORY = ".github"
DEMO_OUTPUTS = ("demo/demo.cast", "demo/demo.gif")
GIT_VARIABLES_HOOK = "--local-env-vars"
POSTINSTALL = "mise deps install"
"""What `[hooks] postinstall` runs, so `mise install` creates .venv."""


def check_environment(project: Project) -> list[SetupFinding]:
    """Check how the project installs and runs its tools, and what it ships."""
    return [
        *(check_uv(project) if project.has_uv_lock else []),
        *check_format_tools(project),
        *(check_python_package(project) if project.is_python else []),
        *check_git_environment(project),
        *check_community_files(project),
        *check_demo_cast(project),
        *check_iglootools_pin(project),
        *check_dependabot(project),
    ]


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
        ("reinstall", "iglootools python reinstall"),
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


def check_format_tools(project: Project) -> list[SetupFinding]:
    """Check that dprint and rumdl are pinned in `[tools]`."""
    tools = table(project.mise, "tools")
    return [
        SetupFinding(MISE_TOML, 1, SetupRule.FORMAT_TOOLS, tool)
        for tool in FORMATTERS
        if tool not in tools
    ]


def check_python_package(project: Project) -> list[SetupFinding]:
    """
    Check the test runner's parallelism, the version and the package's contents.

    The last two only of the project's own package: a workspace member is not published.
    """
    return [
        *check_pytest_xdist(project),
        *(
            [*check_versioning(project), *check_packaging(project)]
            if project.builds_package
            else []
        ),
    ]


def _dev_dependencies(project: Project) -> list[str]:
    group = table(project.pyproject, "dependency-groups").get("dev", [])
    return [entry for entry in cast("list[object]", group) if isinstance(entry, str)]


def check_pytest_xdist(project: Project) -> list[SetupFinding]:
    """
    Check that pytest-xdist is a dev dependency, and each pytest task passes `-n`.

    A suite that shares one expensive resource leaves `-n` off, with an ignore
    comment naming it.
    """
    installed = any(
        entry.startswith("pytest-xdist") for entry in _dev_dependencies(project)
    )
    missing = (
        []
        if installed
        else [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "dev"),
                SetupRule.PYTEST_XDIST,
                "pytest-xdist",
            ),
        ]
    )
    serial = [
        SetupFinding(
            MISE_TOML,
            task_line(project, name),
            SetupRule.PYTEST_XDIST,
            name,
            expected="-n auto",
        )
        for name, task in project.tasks.items()
        if name not in project.generated
        and any(_runs_pytest_serially(command) for command in task_commands(task))
    ]
    return [*missing, *serial]


def _runs_pytest_serially(command: str) -> bool:
    words = command.split()
    return (
        "pytest" in words
        and "-n" not in words
        and not any(word.startswith("--numprocesses") for word in words)
    )


def check_versioning(project: Project) -> list[SetupFinding]:
    """
    Check that the version comes from git tags, guarded against `0.0.0`.

    uv-dynamic-versioning is a build requirement and hatch's version source, with a
    `fallback-version`; git is in uv's cache keys, and `build-verify` exists. Every
    finding is at the `build-backend` line, so one comment there excuses a project
    whose version comes from elsewhere.
    """
    line = pyproject_line(project, "build-backend")
    requires = cast(
        "list[str]",
        table(project.pyproject, "build-system").get("requires", []),
    )
    source = table(project.pyproject, "tool", "hatch", "version").get("source")
    fallback = table(project.pyproject, "tool", "uv-dynamic-versioning").get(
        "fallback-version",
    )
    keys = table(project.pyproject, "tool", "uv").get("cache-keys", [])
    wanted = (
        (
            "requires",
            any(entry.startswith(DYNAMIC_VERSIONING) for entry in requires),
            DYNAMIC_VERSIONING,
        ),
        ("source", source == DYNAMIC_VERSIONING, DYNAMIC_VERSIONING),
        ("fallback-version", fallback is not None, "0.0.0"),
        (
            "cache-keys",
            any(
                isinstance(key, dict) and "git" in key
                for key in cast("list[object]", keys)
            ),
            "{ git = { commit = true, tags = true } }",
        ),
    )
    return [
        *(
            SetupFinding(PYPROJECT, line, SetupRule.VERSIONING, key, expected=expected)
            for key, present, expected in wanted
            if not present
        ),
        *(
            []
            if "build-verify" in project.tasks
            else [SetupFinding(PYPROJECT, line, SetupRule.VERSIONING, "build-verify")]
        ),
    ]


def check_packaging(project: Project) -> list[SetupFinding]:
    """Check that hatchling is told what to package, and leaves `.DS_Store` out."""
    targets = table(project.pyproject, "tool", "hatch", "build", "targets")
    exclude = cast(
        "list[str]",
        table(project.pyproject, "tool", "hatch", "build").get("exclude", []),
    )
    wanted = (
        ("packages", "packages" in table(targets, "wheel")),
        ("only-include", "only-include" in table(targets, "sdist")),
        ("exclude", ".DS_Store" in exclude),
    )
    fixes = {"exclude": AddItem(("tool", "hatch", "build", "exclude"), ".DS_Store")}
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, key),
            SetupRule.PACKAGING,
            key,
            fix=fixes.get(key),
        )
        for key, present in wanted
        if not present
    ]


def check_git_environment(project: Project) -> list[SetupFinding]:
    """Check that a suite whose code runs git clears git's variables first."""
    clears = GIT_VARIABLES_HOOK in (project.conftest or "")
    return (
        [
            SetupFinding(
                Path("tests/conftest.py"),
                1,
                SetupRule.GIT_ENVIRONMENT,
                "pytest_configure",
            ),
        ]
        if project.runs_git and "tests" in project.directories and not clears
        else []
    )


def check_community_files(project: Project) -> list[SetupFinding]:
    """Check that the project keeps no code of conduct or security policy of its own."""
    if project.name == ORGANIZATION_REPOSITORY:
        return []
    return [
        SetupFinding(Path(path), 1, SetupRule.COMMUNITY_FILE, path)
        for path in sorted(project.tracked)
        if Path(path).name in COMMUNITY_FILES
    ]


def check_demo_cast(project: Project) -> list[SetupFinding]:
    """Check that no recording is tracked, and that a demo's are ignored."""
    tracked = [
        SetupFinding(Path(path), 1, SetupRule.DEMO_CAST, path)
        for path in sorted(project.tracked)
        if path.endswith(".cast") or path in DEMO_OUTPUTS
    ]
    ignored = {line.strip().lstrip("/") for line in project.gitignore or ()}
    unignored = [
        SetupFinding(
            GITIGNORE,
            1,
            SetupRule.DEMO_CAST,
            output,
            expected="ignored",
            fix=AddLine(output),
        )
        for output in DEMO_OUTPUTS
        if "demo" in project.directories and output not in ignored
    ]
    return [*tracked, *unignored]


def check_iglootools_pin(project: Project) -> list[SetupFinding]:
    """Check that the iglootools command is a dev dependency pinned to a release."""
    if project.is_common:
        return []
    pinned = any(
        entry.startswith(IGLOOTOOLS_PIN) for entry in _dev_dependencies(project)
    )
    return (
        []
        if pinned
        else [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "dev"),
                SetupRule.IGLOOTOOLS_PIN,
                "iglootools",
                expected=f"{IGLOOTOOLS_PIN}<version>",
            ),
        ]
    )


_ECOSYSTEM = re.compile(r"^\s*-\s*package-ecosystem:\s*[\"']?(?P<name>[\w-]+)")
_NO_VERSION_UPDATES = re.compile(r"^\s*open-pull-requests-limit:\s*0\s*(?:#.*)?$")


def dependabot_entries(lines: Sequence[str]) -> list[tuple[str, int, list[str]]]:
    """Return each `updates:` entry of dependabot.yml: its ecosystem, line, lines."""
    starts = [
        (match["name"], number)
        for number, line in enumerate(lines, start=1)
        if (match := _ECOSYSTEM.match(line)) is not None
    ]
    ends = [line for _, line in starts[1:]] + [len(lines) + 1]
    return [
        (name, start, list(lines[start - 1 : end - 1]))
        for (name, start), end in zip(starts, ends[: len(starts)], strict=True)
    ]


def check_dependabot(project: Project) -> list[SetupFinding]:
    """
    Check that Dependabot does security updates only, and covers uv.lock.

    Every entry keeps version updates off with `open-pull-requests-limit: 0`, leaving
    them to Renovate, and a project with a uv.lock lists the `uv` ecosystem
    (dependency-automation.md › Split Renovate and Dependabot by job, not by ecosystem).
    """
    entries = dependabot_entries(project.dependabot or ())
    missing_uv = (
        [
            SetupFinding(
                DEPENDABOT,
                1,
                SetupRule.DEPENDABOT_UV,
                "uv",
                fix=AddUvUpdates(),
            ),
        ]
        if project.has_uv_lock and all(name != "uv" for name, _, _ in entries)
        else []
    )
    updating = [
        SetupFinding(
            DEPENDABOT,
            line,
            SetupRule.DEPENDABOT_VERSION_UPDATES,
            name,
            fix=DisableVersionUpdates(),
        )
        for name, line, body in entries
        if not any(_NO_VERSION_UPDATES.match(text) for text in body)
    ]
    return [*missing_uv, *updating]
