"""Bump the version in plugin.json, on a branch of its own."""

import re
from pathlib import Path

from iglootools.common.release.plan import PLUGIN_JSON, bump_branch
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import Version
from iglootools.tools.git import local, worktree

_VERSION_FIELD = re.compile(r'("version"\s*:\s*")[^"]*(")')


class VersionFieldError(ValueError):
    """plugin.json has no version field to bump."""

    def __init__(self) -> None:
        """Build the error; it has no fields."""
        super().__init__("no-version-field")


def bump(text: str, version: Version) -> str:
    """
    Set the version in plugin.json's *text* to *version*, leaving the rest untouched.

    Raises VersionFieldError when *text* has no version field.
    """
    bumped, count = _VERSION_FIELD.subn(rf"\g<1>{version}\g<2>", text, count=1)
    if count != 1:
        raise VersionFieldError
    return bumped


def push_bump(
    root: Path,
    base: str,
    version: Version,
    *,
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> None:
    """
    Push plugin.json bumped to *version* on the bump's branch.

    The branch starts from origin's *base*, or from what an earlier run left of it, in a
    temporary worktree of *root*, removed once pushed. Raises GitStepError with git's
    message when a step fails.
    """
    branch = bump_branch(version)
    with worktree.worktree_at_base(
        root,
        base,
        name="release",
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        start = worktree.read_start(work, branch, run=run)
        worktree.switch_to(work, branch, start, run=run)
        plugin_json = work / PLUGIN_JSON
        plugin_json.write_text(
            bump(plugin_json.read_text(encoding="utf-8"), version),
            encoding="utf-8",
        )
        local.commit_and_push(
            work,
            [str(PLUGIN_JSON)],
            f"chore: release {version}",
            branch,
            run=run,
        )
