"""The Python a project supports, and how it is built and typed (python-tooling.md)."""

import re
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddItem, MoveToTy, SetValue
from iglootools.standards.setup.lookup import pyproject_line, table_line
from iglootools.standards.setup.model import MISE_TOML, PYPROJECT, Project, table

_FLOOR = re.compile(r">=\s*3\.(\d+)")


_CEILING = re.compile(r"<\s*3\.(\d+)")


def check_python_version(project: Project) -> list[SetupFinding]:
    """
    Check that the four settings naming the Python version agree.

    `[tools] python` names the latest `3.L.Y`, `requires-python` is `>=3.F,<3.(L+1)`,
    and ruff's target names the floor `F`, as ty's does when it is set at all: ty
    takes the floor from `requires-python` otherwise.
    """
    python = table(project.mise, "tools").get("python")
    latest = re.match(r"3\.(\d+)\.\d+$", str(python)) if python is not None else None
    requires = str(table(project.pyproject, "project").get("requires-python", ""))
    floor = _FLOOR.search(requires)
    ceiling = _CEILING.search(requires)
    ruff = table(project.pyproject, "tool", "ruff").get("target-version")
    ty = table(project.pyproject, "tool", "ty", "environment").get("python-version")
    if latest is None:
        return [
            SetupFinding(MISE_TOML, 1, SetupRule.PYTHON_VERSION, f"python = {python}"),
        ]
    if floor is None or ceiling is None:
        return [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "requires-python"),
                SetupRule.PYTHON_VERSION,
                f"requires-python = {requires!r}",
                expected=f">=3.F,<3.{int(latest[1]) + 1}",
            ),
        ]
    low, top = floor[1], int(latest[1]) + 1
    wanted = (
        (("project", "requires-python"), int(ceiling[1]), top, f">=3.{low},<3.{top}"),
        (("tool", "ruff", "target-version"), ruff, f"py3{low}", f"py3{low}"),
        *(
            [
                (
                    ("tool", "ty", "environment", "python-version"),
                    ty,
                    f"3.{low}",
                    f"3.{low}",
                ),
            ]
            if ty is not None
            else []
        ),
    )
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, keys[-1]),
            SetupRule.PYTHON_VERSION,
            keys[-1],
            expected=expected,
            fix=SetValue(keys, expected),
        )
        for keys, value, right, expected in wanted
        if value != right
    ]


MEMBER_BACKEND = "hatchling.build"
"""What builds a workspace member (iglootools-cli.md › Set the package up)."""


def check_build_constraints(project: Project) -> list[SetupFinding]:
    """
    Check that the build backend is pinned in `build-constraint-dependencies`.

    Without a package of its own, the project's workspace members have one, built with
    the backend that iglootools-cli.md gives them.
    """
    backend = str(
        table(project.pyproject, "build-system").get("build-backend", "")
        if project.builds_package
        else MEMBER_BACKEND,
    )
    name = backend.split(".", maxsplit=1)[0]
    pins = cast(
        "list[str]",
        table(project.pyproject, "tool", "uv").get(
            "build-constraint-dependencies",
            [],
        ),
    )
    return (
        []
        if not name or any(pin.startswith(f"{name}==") for pin in pins)
        else [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "build-backend"),
                SetupRule.BUILD_CONSTRAINTS,
                name,
            ),
        ]
    )


def check_build_hashes(project: Project) -> list[SetupFinding]:
    """Check that the build constraints are committed with their hashes."""
    pins = table(project.pyproject, "tool", "uv").get("build-constraint-dependencies")
    return (
        [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "build-constraint-dependencies"),
                SetupRule.BUILD_HASHES,
                "build-constraints.txt",
            ),
        ]
        if pins and "build-constraints.txt" not in project.tracked
        else []
    )


TY_SETTINGS: tuple[tuple[str, str, object], ...] = (
    ("rules", "all", "error"),
    ("analysis", "respect-type-ignore-comments", False),
    ("terminal", "error-on-warning", True),
    # ide.md › Pin the venv for ty in [tool.ty.environment].
    ("environment", "python", ".venv"),
)
"""Each `[tool.ty.<table>]` setting python-tooling.md asks for, with its value."""


def check_ty(project: Project) -> list[SetupFinding]:
    """
    Check ty's settings, what it includes, and that no `[tool.pyright]` is left.

    Every rule is an error, only ty's own suppressions count, a warning fails the
    run, the venv is pinned, and `src` and `tests` are checked where they exist.
    """
    include = cast(
        "list[str]",
        table(project.pyproject, "tool", "ty", "src").get("include", []),
    )
    tools = table(project.pyproject, "tool")
    move = MoveToTy() if "pyright" in tools and "ty" not in tools else None
    return [
        *(
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, key),
                SetupRule.TY_CONFIG,
                f"[tool.ty.{name}] {key} = {found!r}",
                expected=repr(value),
                fix=move or SetValue(("tool", "ty", name, key), value),
            )
            for name, key, value in TY_SETTINGS
            if (found := table(project.pyproject, "tool", "ty", name).get(key)) != value
        ),
        *(
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "include"),
                SetupRule.TY_CONFIG,
                f"[tool.ty.src] include = {include!r}",
                expected=repr(directory),
                fix=move or AddItem(("tool", "ty", "src", "include"), directory),
            )
            for directory in ("src", "tests")
            if directory in project.directories and directory not in include
        ),
        *(
            [
                SetupFinding(
                    PYPROJECT,
                    table_line(project, "tool.pyright"),
                    SetupRule.TY_CONFIG,
                    "[tool.pyright]",
                    expected="its settings in [tool.ty]",
                    fix=move,
                ),
            ]
            if table(project.pyproject, "tool", "pyright")
            else []
        ),
    ]
