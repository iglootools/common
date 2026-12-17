"""
The rules about each tool's own configuration, beyond the tasks that run it.

ruff, pytest and import-linter in `pyproject.toml`, and the patching fixture in a
`conftest.py` (python-tooling.md). Each is a setting nothing fails on when it is wrong:
the tool runs, and checks less than the project thinks.
"""

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from iglootools.projectsetup.rules import (
    PYPROJECT,
    Project,
    SetupFinding,
    SetupRule,
    pyproject_line,
    table,
)

ADR_003_IGNORES = frozenset(
    {
        "D203",
        "D212",
        "CPY001",
        "TC001",
        "TC002",
        "TC003",
        "RET505",
        "RET506",
        "RET507",
        "RET508",
        "C901",
        "PLR0911",
        "PLR0912",
        "PLR0913",
        "S603",
        "S607",
    },
)
"""The ruff rules every project ignores, each for the reason ADR-003 gives."""

RUFF_SETTINGS: tuple[tuple[tuple[str, ...], object], ...] = (
    (("select",), ["ALL"]),
    (("preview",), True),
    (("explicit-preview-rules",), True),
    (("flake8-tidy-imports", "ban-relative-imports"), "all"),
    (("pylint", "max-statements"), 30),
    (("isort", "combine-as-imports"), True),
)
"""The settings of `[tool.ruff.lint]` every project shares, by their keys under it."""

RUFF_PREVIEW_RULES = ("PLW1514",)
"""The preview rules `extend-select` turns on, which `select = ["ALL"]` leaves out."""

REFACTORING_IGNORE = ("tmp-refactoring/**", "INP001")
"""A refactoring's script is a standalone file, not a module of a package (git.md)."""

_MONKEYPATCH = re.compile(r"^\s*def monkeypatch\(", re.MULTILINE)
_FAILS = re.compile(r"\bfail\(")
_XDIST_OPTION = re.compile(r"^(?:-n(?:\d+|auto|logical)?|--numprocesses.*|-n=.*)$")


def check_tool_config(project: Project) -> list[SetupFinding]:
    """Check how each tool is configured, where the project uses it."""
    return [
        *(
            [
                *check_ruff(project),
                *check_pytest_addopts(project),
                *check_patching_fixture(project),
                *check_boundaries(project),
            ]
            if project.is_python
            else []
        ),
    ]


# python-tooling.md


def check_ruff(project: Project) -> list[SetupFinding]:
    """
    Check that `[tool.ruff.lint]` selects every rule but ADR-003's, as common does.

    A project may ignore more, for an exception of its own.
    """
    lint = table(project.pyproject, "tool", "ruff", "lint")
    ignored = set(_strings(lint.get("ignore")))
    extended = set(_strings(lint.get("extend-select")))
    pattern, rule = REFACTORING_IGNORE
    per_file = _strings(table(lint, "per-file-ignores").get(pattern))
    return [
        *(
            _ruff_finding(project, ".".join(keys), repr(_toml_value(value)))
            for keys, value in RUFF_SETTINGS
            if _get(lint, keys) != value
        ),
        *(
            _ruff_finding(project, "ignore", code)
            for code in sorted(ADR_003_IGNORES - ignored)
        ),
        *(
            _ruff_finding(project, "extend-select", code)
            for code in RUFF_PREVIEW_RULES
            if code not in extended
        ),
        *(
            [_ruff_finding(project, f"per-file-ignores.{pattern!r}", rule)]
            if rule not in per_file
            else []
        ),
    ]


def _ruff_finding(project: Project, key: str, expected: str) -> SetupFinding:
    line = pyproject_line(project, key.rsplit(".", maxsplit=1)[-1].strip("'"))
    return SetupFinding(PYPROJECT, line, SetupRule.RUFF_CONFIG, key, expected=expected)


def _toml_value(value: object) -> object:
    """Return *value* as TOML writes it, for a message: `true`, not `True`."""
    return str(value).lower() if isinstance(value, bool) else value


def _get(data: Mapping[str, object], keys: Sequence[str]) -> object:
    current: object = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = cast("Mapping[str, object]", current).get(key)
    return current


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
        for word in (options.split() if isinstance(options, str) else _strings(options))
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


def check_boundaries(project: Project) -> list[SetupFinding]:
    """
    Check that import-linter is configured, so the boundaries check runs at all.

    `lint-boundaries` runs only where `[tool.importlinter]` names a root package with
    a contract, so a project without one checks no boundary and says nothing.
    """
    linter = table(project.pyproject, "tool", "importlinter")
    contracts = linter.get("contracts")
    wanted = (
        ("root_package", "root_package" in linter or "root_packages" in linter),
        ("include_external_packages", linter.get("include_external_packages") is True),
        (
            "contracts",
            isinstance(contracts, list) and bool(cast("list[object]", contracts)),
        ),
    )
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, key),
            SetupRule.BOUNDARIES_CONFIG,
            key,
        )
        for key, present in wanted
        if not present
    ]


def _strings(value: object) -> list[str]:
    items = cast("list[object]", value) if isinstance(value, list) else []
    return [item for item in items if isinstance(item, str)]
