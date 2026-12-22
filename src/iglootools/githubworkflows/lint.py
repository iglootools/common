"""
Linting the GitHub Actions workflows git tracks with arbitre.

arbitre runs with the settings every project shares (arbitre.yaml, beside this
module) under the project's own; the rules it has no check for are workflowrules.py's.

arbitre checks a workflow's syntax, expressions, action inputs and job graph, its
security posture (script injection, token permissions, dangerous triggers, cache
poisoning) and policy (pinned actions, timeouts), and runs shellcheck on each `run:`
script. Left to find shellcheck on PATH, it skips it with only a note when it is
missing, so the caller resolves shellcheck first and passes its path, failing when it
is missing rather than linting half of each workflow.
"""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

WORKFLOWS_DIR = Path(".github/workflows")
_WORKFLOW_SUFFIXES = (".yml", ".yaml")


def workflow_files(root: Path) -> list[Path]:
    """
    Find the tracked workflow files under *root*'s .github/workflows/.

    Only the directory's own files: GitHub runs no workflow from a subdirectory. The
    paths are relative to *root*.
    """
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--", str(WORKFLOWS_DIR)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\0")
    return [
        path
        for path in map(Path, filter(None, tracked))
        if path.parent == WORKFLOWS_DIR and path.suffix in _WORKFLOW_SUFFIXES
    ]


PROJECT_CONFIG = Path(".github/arbitre.yaml")
"""The project's own arbitre settings, layered over the shared ones."""

LEGACY_PROJECT_CONFIG = Path(".github/jactionlint.yaml")
"""Where the project's settings lived before jactionlint was renamed arbitre."""

SHARED_CONFIG = Path(__file__).with_name("arbitre.yaml")
"""The arbitre settings every project shares, shipped with the package."""


def compose_config(shared: Path, project: Path | None) -> str:
    """
    Return an arbitre config that extends *shared*, then *project* when it exists.

    arbitre reads `.github/arbitre.yaml` only when no `--config-file` is given,
    so the project's file is extended too, after the shared one, so that it wins: its
    `ignores:`, and any rule it sets to another level.
    """
    extended = [shared, *([project] if project is not None else [])]
    return "extends:\n" + "".join(f"  - {json.dumps(str(p))}\n" for p in extended)


def arbitre_command(
    workflows: Sequence[Path],
    shellcheck: str,
    config: Path,
) -> list[str]:
    """Return the arbitre command linting *workflows*, `run:` scripts included."""
    # --pyflakes= turns the Python check off rather than leaving it to whether pyflakes
    # happens to be on PATH, so a workflow passes or fails the same on every machine.
    # Workflows run tasks, not inline Python (workflows.md › Keep workflows thin).
    return [
        "arbitre",
        f"--shellcheck={shellcheck}",
        "--pyflakes=",
        f"--config-file={config}",
        *map(str, workflows),
    ]


LISTING_DOCUMENTS = (Path("docs/continuous-integration.md"), Path("CONTRIBUTING.md"))
"""Where a project lists its workflows: the first, or the second without a docs/."""


def listing_document(root: Path) -> Path:
    """Return the document that lists *root*'s workflows, relative to *root*."""
    return next(
        (doc for doc in LISTING_DOCUMENTS if (root / doc).is_file()),
        LISTING_DOCUMENTS[0],
    )


def run_in(command: Sequence[str], directory: Path) -> int:
    """Run *command* in *directory*, output to the terminal; return its exit status."""
    return subprocess.run(command, cwd=directory, check=False).returncode
