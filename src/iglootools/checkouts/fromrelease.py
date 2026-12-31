"""
The command that adopts a release of common with that release's own iglootools.

What a release renames and generates is known to its own code, and the iglootools that
sync runs as is often an older one: a project's, or the workspace's before sync moved
it. uvx runs the release's without installing it anywhere.

It calls `adopt-common`, the hidden name of `pins adopt`: any release has to understand
what any other calls it, and the releases before 8.0.0 know only that name.
"""

from enum import StrEnum
from pathlib import Path

from iglootools.foundation.versions import Version
from iglootools.pins import commonreleases


class Scope(StrEnum):
    """The scope whose adopt-common runs: one project, or every one."""

    REPO = "repo"
    WORKSPACE = "workspace"


def adopt_command(
    scope: Scope,
    root: Path,
    version: Version,
    *,
    dry_run: bool,
) -> list[str]:
    """
    Return the command that adopts *version* at *root* with that release's iglootools.

    It leaves the Claude Code plugins to sync, which updates them itself.
    """
    source = f"iglootools @ git+https://github.com/{commonreleases.COMMON.slug}@{version.tag}"
    return [
        *("mise", "exec", "--", "uvx", "--from", source),
        *("iglootools", "--root", str(root), scope, "adopt-common", str(version)),
        "--skip-plugin",
        *(["--dry-run"] if dry_run else []),
    ]
