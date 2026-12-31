"""The rule that leaves version updates to Renovate, not Dependabot."""

import re
from collections.abc import Sequence

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddUvUpdates, DisableVersionUpdates
from iglootools.standards.setup.model import DEPENDABOT, Project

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
