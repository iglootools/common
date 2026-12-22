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
_DEPENDABOT_CONFIGS = (Path(".github/dependabot.yml"), Path(".github/dependabot.yaml"))
_ACTIONS_LOCK = WORKFLOWS_DIR / "actions.lock"
_ACTION_NAMES = ("action.yml", "action.yaml")

ARBITRE_GLOBS = (
    f"{WORKFLOWS_DIR.as_posix()}/*.yml",
    f"{WORKFLOWS_DIR.as_posix()}/*.yaml",
    *(config.as_posix() for config in _DEPENDABOT_CONFIGS),
    _ACTIONS_LOCK.as_posix(),
    *(f"**/{name}" for name in _ACTION_NAMES),
)
"""The files arbitre lints, as globs over paths relative to the root."""


def is_workflow(path: Path) -> bool:
    """
    Tell whether *path*, relative to the root, is a workflow file.

    Only the directory's own files: GitHub runs no workflow from a subdirectory.
    """
    return path.parent == WORKFLOWS_DIR and path.suffix in _WORKFLOW_SUFFIXES


def is_arbitre_file(path: Path) -> bool:
    """
    Tell whether arbitre lints *path*, relative to the root.

    A workflow, the Dependabot configuration, a composite action (action.yml in any
    directory) or the Actions lock file: what arbitre checks in a repository when no
    file is named.
    """
    return (
        is_workflow(path)
        or path in _DEPENDABOT_CONFIGS
        or path == _ACTIONS_LOCK
        or path.name in _ACTION_NAMES
    )


def _tracked_files(root: Path) -> list[Path]:
    tracked = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\0")
    return [Path(name) for name in tracked if name]


def workflow_files(root: Path) -> list[Path]:
    """Find the tracked workflow files under *root*, relative to it."""
    return [path for path in _tracked_files(root) if is_workflow(path)]


def arbitre_files(root: Path) -> list[Path]:
    """Find the tracked files under *root* arbitre lints, relative to it."""
    return [path for path in _tracked_files(root) if is_arbitre_file(path)]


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
    files: Sequence[Path],
    shellcheck: str,
    config: Path,
) -> list[str]:
    """Return the arbitre command linting *files*, the workflows' `run:` scripts too."""
    # --pyflakes= turns the Python check off rather than leaving it to whether pyflakes
    # happens to be on PATH, so a workflow passes or fails the same on every machine.
    # Workflows run tasks, not inline Python (workflows.md › Keep workflows thin).
    return [
        "arbitre",
        f"--shellcheck={shellcheck}",
        "--pyflakes=",
        f"--config-file={config}",
        *map(str, files),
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
