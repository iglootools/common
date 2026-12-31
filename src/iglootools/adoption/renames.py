"""
The iglootools commands a release renamed, and rewriting their old names in a project.

A project calls iglootools commands by name, in its mise tasks above all, and runs the
release it pins, so once it adopts a release that renamed one, the old name fails its
own checks. Adopting therefore rewrites each old name to the new in the project's
tracked files, in the commit that moves the pins, and the pull request passes and
merges.

A rename stays listed while a project may still pin a release from before it.
"""

import re
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.pins.references import SKIPPED

_NEW_NAMES: dict[str, str] = {
    # 8.0.0: every command is a scope, a group and a command.
    "preflight": "doctor",
    "clean": "repo project clean",
    "mise lock-check": "repo checks lint lock-mise",
    "shell lint": "repo checks lint shell",
    "python lint": "repo checks lint python",
    **{
        f"{group} {command}": f"repo {group} {command}"
        for group, commands in {
            "python": ("verify-version", "build", "reinstall", "dev-version"),
            "docs": ("toc", "depgraph", "cli", "tasks", "lint"),
            "demo": ("record", "upload"),
            "github-workflows": (
                "checkout-release",
                "link-report",
                "retry-scheduled",
                "generate",
                "lint",
            ),
        }.items()
        for command in commands
    },
    **{
        f"{scope} {old}": f"{scope} {new}"
        for scope in ("repo", "workspace")
        for old, new in {
            "sync": "checkouts sync",
            "status": "checkouts status",
            "prune-branches": "checkouts prune-branches",
            "preflight": "checks preflight",
            "preflight-quick": "checks preflight --quick",
            "lint": "checks lint",
            "fmt": "checks fmt",
            "gen": "checks gen",
            "lock": "checks lock",
            "test": "checks test",
            "checks": "checks list",
            "run": "project run",
            "adopt-common": "pins adopt",
            "lint-common-pins": "pins lint",
            "lint-setup": "setup lint",
            "github-settings": "github-settings apply",
            "renovate": "pull-requests renovate",
        }.items()
    },
    "workspace init": "workspace checkouts init",
    "workspace clone": "workspace checkouts clone",
    "repo mise-tasks": "repo checks mise-tasks",
    "repo lint-commits": "repo commits lint",
    **{
        f"repo lock-{lock}": f"repo checks lock {lock}"
        for lock in ("mise", "uv", "build", "pnpm")
    },
    "repo lock-build-check": "repo checks lint lock-build",
    **{
        f"repo {command}": f"repo pull-requests {command}"
        for command in (
            "renovate-dry-run",
            "watch-ci",
            "merge-when-green",
            "ship",
        )
    },
    # Before 8.0.0: each goes straight to the name it has now.
    "common adopt-all": "workspace pins adopt",
    "common adopt": "repo pins adopt",
    "common check-pins": "repo pins lint",
    "build": "repo project run",
    "python clean": "repo project clean",
    "github lint": "repo github-workflows lint",
    "github checkout-release": "repo github-workflows checkout-release",
    "github link-report": "repo github-workflows link-report",
    "github merge-when-green": "repo pull-requests merge-when-green",
    "github prune-branches": "repo checkouts prune-branches",
}
"""Each old name, without the `iglootools` before it, and the name it has now."""

_NOW_GROUPS: dict[str, str] = {
    "repo checks": "list|preflight|lint|fmt|gen|lock|test|mise-tasks",
    "workspace checks": "list|preflight|lint|fmt|gen|lock|test",
    "repo github-settings": "apply",
    "workspace github-settings": "apply",
}
"""
The old names that are groups now, with their commands.

Adopting runs at every release, so a name already new has to stay as it is.
"""

# Whole names only: `common adopt` must not match inside `common adopt-all`, nor
# `build` inside `python build`.
RENAMED: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (
        re.compile(
            rf"\biglootools {old}(?![\w-])"
            + (rf"(?! (?:{_NOW_GROUPS[old]})\b)" if old in _NOW_GROUPS else ""),
        ),
        f"iglootools {new}",
    )
    for old, new in _NEW_NAMES.items()
)


def rename(text: str) -> tuple[str, int]:
    """Return *text* with every renamed command's old name replaced, and how many."""
    count = 0
    for pattern, new in RENAMED:
        text, found = pattern.subn(new, text)
        count += found
    return text, count


def candidate_files(root: Path, *, run: Run = capture) -> list[Path]:
    """List the tracked files under *root* naming an iglootools command, locks aside."""
    names = run(["git", "ls-files", "-z"], root).stdout.split("\0")
    return [
        root / name
        for name in names
        if name and not name.startswith(SKIPPED) and _names_a_command(root / name)
    ]


def _names_a_command(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError, OSError:
        return False
    return "iglootools " in text
