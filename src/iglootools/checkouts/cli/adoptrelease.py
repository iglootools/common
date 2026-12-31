"""Adopt a release of common before a sync, with that release's code."""

import os
import subprocess
from pathlib import Path

from iglootools.checkouts import fromrelease
from iglootools.cliwiring.console import warn
from iglootools.foundation import process
from iglootools.foundation.versions import Version


def adopt_from_release(
    scope: fromrelease.Scope,
    root: Path,
    version: Version,
    *,
    dry_run: bool,
) -> bool:
    """
    Run `pins adopt` at *root* from release *version*, before a sync; tell if it worked.

    Its output goes straight to the terminal, live board included.
    """
    result = subprocess.run(
        fromrelease.adopt_command(scope, root, version, dry_run=dry_run),
        cwd=root,
        env=process.child_environment(os.environ),
        check=False,
    )
    if result.returncode != 0:
        warn(f"Adopting common {version} failed; syncing what is there.")
    return result.returncode == 0
