"""
The wording of `iglootools repo checks list`, for the CLI to print.

Only CLI code imports this module: the coverage is computed as values, and this turns
it into the listing a user reads, or the JSON a script reads.
"""

from typing import Any

from iglootools.standards.checks.coverage import CheckFiles, Coverage, group_by_type
from iglootools.standards.checks.model import Family, check_command

NO_FIXED_SET = "no fixed set of files"


def format_coverage(coverage: Coverage, *, files: bool) -> list[str]:
    """Return the listing: each check by family, then the files no check reads."""
    return [
        *(
            line
            for family in Family
            for line in _format_family(family, coverage.checks, files=files)
        ),
        *_format_uncovered(coverage.uncovered, files=files),
    ]


def _format_family(
    family: Family,
    checks: tuple[CheckFiles, ...],
    *,
    files: bool,
) -> list[str]:
    members = [found for found in checks if found.check.family == family]
    if not members:
        return []
    return [
        str(family),
        *(line for found in members for line in _format_check(found, files=files)),
    ]


def _format_check(found: CheckFiles, *, files: bool) -> list[str]:
    check = found.check
    labels = [
        check.task,
        *([f"fix: {check_command(*check.fix)}"] if check.fix is not None else []),
        *(["quick" if check.quick else "slow"] if check.family == Family.TEST else []),
        *(["own command"] if check.own else []),
    ]
    return [
        f"  {check.name} ({', '.join(labels)}): {check.description}",
        *(f"    rule: {rule.document} › {rule.heading}" for rule in check.rules),
        f"    {_format_files(found)}",
        *(f"      {path}" for path in (found.paths or ()) if files),
    ]


def _format_files(found: CheckFiles) -> str:
    if found.paths is None:
        return NO_FIXED_SET
    globs = ", ".join(found.globs) or "none"
    exclude = f", less {', '.join(found.exclude)}" if found.exclude else ""
    return f"{_count(len(found.paths))}: {globs}{exclude}"


def _format_uncovered(uncovered: tuple[str, ...], *, files: bool) -> list[str]:
    if not uncovered:
        return ["Every tracked file is read by a check."]
    return [
        f"Read by no check: {_count(len(uncovered))}",
        *(
            line
            for kind, paths in group_by_type(uncovered).items()
            for line in [
                f"  {kind}: {len(paths)}",
                *(f"    {path}" for path in paths if files),
            ]
        ),
    ]


def _count(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


def coverage_json(coverage: Coverage) -> dict[str, Any]:
    """Return the coverage as JSON data: each check with its files, then the rest."""
    return {
        "checks": [
            {
                "family": str(found.check.family),
                "name": found.check.name,
                "task": found.check.task,
                "description": found.check.description,
                "fix": (
                    None if found.check.fix is None else check_command(*found.check.fix)
                ),
                "quick": found.check.quick,
                "own": found.check.own,
                "rules": [
                    {"document": str(rule.document), "heading": rule.heading}
                    for rule in found.check.rules
                ],
                "globs": list(found.globs),
                "exclude": list(found.exclude),
                "file_count": None if found.paths is None else len(found.paths),
                "files": None if found.paths is None else list(found.paths),
            }
            for found in coverage.checks
        ],
        "uncovered": {
            "file_count": len(coverage.uncovered),
            "by_type": group_by_type(coverage.uncovered),
        },
    }
