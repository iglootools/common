"""What `workspace checks` runs in each project: its own `repo checks`."""

from collections.abc import Sequence
from pathlib import Path

from iglootools.foundation.process import Run
from iglootools.projectfacts import locks
from iglootools.projectfacts.owncommands import project_iglootools
from iglootools.workspace.run import Launch, RunReason, RunReasonKind


def checks_launch(args: Sequence[str], *, run: Run, check: str | None = None) -> Launch:
    """
    Return what runs `iglootools repo checks` with *args*, the one each project locks.

    With *check*, a check or group that must be the second of *args*, after its family:
    a project without it has nothing to run. It is asked of the project's iglootools,
    since a check may be new in a later release, or be the project's own.
    """

    def launch(path: Path) -> tuple[str, ...] | RunReason:
        if not locks.locks_iglootools(path):
            return RunReason(RunReasonKind.NO_IGLOOTOOLS)
        if check is not None:
            family = args[0]
            listed = run(project_iglootools("repo", "checks", family, "--list"), path)
            if listed.returncode != 0:
                said = listed.stderr.strip() or listed.stdout.strip()
                return RunReason(RunReasonKind.CHECKS_UNLISTED, error=said)
            if check not in _first_words(listed.stdout):
                return RunReason(
                    RunReasonKind.NO_SUCH_CHECK,
                    subject=f"{family} {check}",
                )
        return project_iglootools("repo", "checks", *args)

    return launch


def _first_words(listing: str) -> set[str]:
    """Return the first word of each indented line of a `--list`: a check or group."""
    return {
        line.split()[0]
        for line in listing.splitlines()
        if line.startswith("  ") and line.strip()
    }
