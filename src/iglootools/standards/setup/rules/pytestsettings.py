"""pytest's settings, and the fixture for the documented patches (python-tooling.md)."""

import re
from pathlib import Path

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import (
    AddItem,
)
from iglootools.standards.setup.lookup import pyproject_line
from iglootools.standards.setup.model import PYPROJECT, Project, table
from iglootools.standards.setup.rules.values import strings

_MONKEYPATCH = re.compile(r"^\s*def monkeypatch\(", re.MULTILINE)


_FAILS = re.compile(r"\bfail\(")


_XDIST_OPTION = re.compile(r"^(?:-n(?:\d+|auto|logical)?|--numprocesses.*|-n=.*)$")


OPEN_RESOURCE_FILTERS = (
    "error::ResourceWarning",
    "error::pytest.PytestUnraisableExceptionWarning",
)
"""
The `filterwarnings` that fail a test leaving a file or a socket open.

Python warns while it discards the object, where nothing can catch an exception, so
pytest turns the first error into the second warning.
"""


def check_open_resources(project: Project) -> list[SetupFinding]:
    """Check that pytest fails a test that leaves a resource open."""
    if "tests" not in project.directories:
        return []
    native = table(project.pyproject, "tool", "pytest")
    ini = table(native, "ini_options")
    # pytest refuses a project that configures it in both tables.
    is_native = not ini and bool(native)
    configured, prefix = (
        (native, ("tool", "pytest"))
        if is_native
        else (ini, ("tool", "pytest", "ini_options"))
    )
    filters = strings(configured.get("filterwarnings"))
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, "filterwarnings"),
            SetupRule.PYTEST_OPEN_RESOURCES,
            "filterwarnings",
            expected=wanted,
            fix=AddItem((*prefix, "filterwarnings"), wanted),
        )
        for wanted in OPEN_RESOURCE_FILTERS
        if wanted not in filters
    ]


def check_pytest_addopts(project: Project) -> list[SetupFinding]:
    """Check that `addopts` leaves `-n` to the suites (Run test suites in parallel)."""
    found = [
        options
        for options in (
            table(project.pyproject, "tool", "pytest", "ini_options").get("addopts"),
            table(project.pyproject, "tool", "pytest").get("addopts"),
        )
        if options is not None
    ]
    words = [
        word
        for options in found
        for word in (options.split() if isinstance(options, str) else strings(options))
    ]
    return (
        [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "addopts"),
                SetupRule.PYTEST_XDIST,
                "addopts",
                expected="no -n",
            ),
        ]
        if any(_XDIST_OPTION.match(word) for word in words)
        else []
    )


def check_patching_fixture(project: Project) -> list[SetupFinding]:
    """
    Check that the root `conftest.py` fails the monkeypatch fixture, and no other one.

    A `monkeypatch` fixture in any other `conftest.py` would re-enable patching for
    its whole directory (python-tooling.md › Enforce the patching rule).
    """
    if "tests" not in project.directories:
        return []
    root = project.conftest or ""
    disabled = _MONKEYPATCH.search(root) is not None and _FAILS.search(root) is not None
    return [
        *(
            []
            if disabled
            else [
                SetupFinding(
                    Path("tests/conftest.py"),
                    1,
                    SetupRule.PATCHING_FIXTURE,
                    "tests/conftest.py",
                    expected="a monkeypatch fixture calling pytest.fail",
                ),
            ]
        ),
        *(
            SetupFinding(
                Path(path),
                _line_of(text, _MONKEYPATCH),
                SetupRule.PATCHING_FIXTURE,
                path,
            )
            for path, text in project.conftests.items()
            if path != "tests/conftest.py" and _MONKEYPATCH.search(text)
        ),
    ]


def _line_of(text: str, pattern: re.Pattern[str]) -> int:
    match = pattern.search(text)
    return text.count("\n", 0, match.start()) + 1 if match else 1
