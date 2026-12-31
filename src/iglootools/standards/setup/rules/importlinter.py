"""import-linter's contracts, and what they leave out (python-tooling.md)."""

from collections.abc import Sequence
from itertools import accumulate
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import SetValue
from iglootools.standards.setup.lookup import pyproject_line
from iglootools.standards.setup.model import PYPROJECT, Project, table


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
            fix=SetValue(("tool", "importlinter", key), value=True)
            if key == "include_external_packages" and linter
            else None,
        )
        for key, present in wanted
        if not present
    ]


def check_ignore_imports(project: Project) -> list[SetupFinding]:
    """Check that each `ignore_imports` entry gives its reason in a comment."""
    lines = [line.strip() for line in project.pyproject_lines]

    def is_inside(inside: bool, line: str) -> bool:  # noqa: FBT001 -- accumulate passes it positionally
        if line.startswith("ignore_imports"):
            return not line.endswith("]")
        return inside and not line.startswith("]")

    _, *inside = accumulate(lines, is_inside, initial=False)
    return [
        finding
        for number, (line, listed) in enumerate(
            zip(lines, inside, strict=True),
            start=1,
        )
        for finding in (
            _unexplained_entry(lines, number, line)
            if listed
            else _lenient_alerting(number, line)
        )
    ]


def _unexplained_entry(
    lines: Sequence[str],
    number: int,
    line: str,
) -> list[SetupFinding]:
    explained = "#" in line or _explained(lines, number)
    return (
        [
            SetupFinding(
                PYPROJECT,
                number,
                SetupRule.IGNORE_IMPORTS_REASON,
                line.rstrip(","),
            ),
        ]
        if line.startswith('"') and not explained
        else []
    )


def _lenient_alerting(number: int, line: str) -> list[SetupFinding]:
    return (
        [
            SetupFinding(
                PYPROJECT,
                number,
                SetupRule.IGNORE_IMPORTS_REASON,
                line,
                expected='"error"',
            ),
        ]
        if line.startswith("unmatched_ignore_imports_alerting")
        and '"error"' not in line
        else []
    )


def _explained(lines: Sequence[str], number: int) -> bool:
    """
    Whether the entry at *number* sits under a comment, alone or heading its group.

    The entries between it and the comment are the group the comment explains.
    """
    for line in reversed(lines[: number - 1]):
        stripped = line.strip()
        if stripped.startswith("#"):
            return True
        if not stripped.startswith('"'):
            return False
    return False
