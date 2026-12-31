"""The rules on a Python package: its tests, version and contents."""

from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddItem
from iglootools.standards.setup.lookup import pyproject_line, task_commands, task_line
from iglootools.standards.setup.model import MISE_TOML, PYPROJECT, Project, table

DYNAMIC_VERSIONING = "uv-dynamic-versioning"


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


def dev_dependencies(project: Project) -> list[str]:
    """Return the dev group's requirements, as written."""
    group = table(project.pyproject, "dependency-groups").get("dev", [])
    return [entry for entry in cast("list[object]", group) if isinstance(entry, str)]


def check_pytest_xdist(project: Project) -> list[SetupFinding]:
    """
    Check that pytest-xdist is a dev dependency, and each pytest task passes `-n`.

    A suite that shares one expensive resource leaves `-n` off, with an ignore
    comment naming it.
    """
    installed = any(
        entry.startswith("pytest-xdist") for entry in dev_dependencies(project)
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
    `fallback-version`, which `repo python build` refuses; git is in uv's cache keys.
    Every finding is at the `build-backend` line, so one comment there excuses a project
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
        SetupFinding(PYPROJECT, line, SetupRule.VERSIONING, key, expected=expected)
        for key, present, expected in wanted
        if not present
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
