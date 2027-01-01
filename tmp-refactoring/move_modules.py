"""
Move the modules of one step to where their command says they are, and their callers.

Run it from the repository root, on the commit before the one it made:

    uv run --no-sync python tmp-refactoring/move_modules.py <step>
    uv run --no-sync iglootools repo checks fmt
"""

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOTS = ("src", "tests", "docs", "guidelines", ".github")
SRC = "src/iglootools"
CLI = '"""The commands of this domain, and what they share."""\n'
REPO = '"""The commands of `iglootools repo` that are this domain\'s."""\n'
WORKSPACE = '"""The commands of `iglootools workspace` that are this domain\'s."""\n'


@dataclass(frozen=True)
class Step:
    """Files to move, files to add or remove, and the text each move changes."""

    moves: tuple[tuple[str, str], ...]
    edits: tuple[tuple[str, str], ...]
    """Regular expressions and their replacements, in every tracked text file."""
    added: tuple[tuple[str, str], ...] = ()
    removed: tuple[str, ...] = ()


def _both(before: str, after: str) -> tuple[tuple[str, str], ...]:
    return tuple(
        (f"{SRC}/{before.format(scope)}", f"{SRC}/{after.format(scope)}")
        for scope in ("repo", "workspace")
    )


def _packages(package: str) -> tuple[tuple[str, str], ...]:
    cli = f"{SRC}/{package}/cli"
    return (
        (f"{cli}/__init__.py", CLI),
        (f"{cli}/repo/__init__.py", REPO),
        (f"{cli}/workspace/__init__.py", WORKSPACE),
    )


NAMES = Step(
    moves=(
        *_both("pins/cli/{}/lint_common_pins_cmd.py", "pins/cli/{}/lint_cmd.py"),
        *_both("adoption/cli/{}/adopt_common_cmd.py", "adoption/cli/{}/adopt_cmd.py"),
        (
            f"{SRC}/standards/docs/cli/cli_reference_cmd.py",
            f"{SRC}/standards/docs/cli/cli_cmd.py",
        ),
    ),
    edits=(
        (
            r"(pins\.cli\.\w+) import lint_common_pins_cmd",
            r"\1 import lint_cmd as pins_lint_cmd",
        ),
        (
            r"\blint_common_pins_cmd\.lint_common_pins_cmd\b",
            "pins_lint_cmd.lint_cmd",
        ),
        (r"\blint_common_pins_cmd\b", "lint_cmd"),
        (r"\badopt_common_cmd\b", "adopt_cmd"),
        (r"\bcli_reference_cmd\b", "cli_cmd"),
    ),
)

_SCOPE_IMPORT = r"from iglootools\.standards\.cli\.{} import \(\n(?:    \w+,\n)+\)\n"

STANDARDS_CLI = Step(
    moves=(
        *_both("standards/cli/{}/checks_cmd.py", "standards/checks/cli/{}/list_cmd.py"),
        *_both(
            "standards/cli/{}/lint_setup_cmd.py",
            "standards/setup/cli/{}/lint_cmd.py",
        ),
        *_both(
            "standards/cli/{}/github_settings_cmd.py",
            "standards/github/cli/{}/apply_cmd.py",
        ),
        (
            f"{SRC}/standards/cli/repo/family_cmds.py",
            f"{SRC}/standards/checks/cli/repo/family_cmds.py",
        ),
        (
            f"{SRC}/standards/cli/repo/lint_commits_cmd.py",
            f"{SRC}/standards/commits/cli.py",
        ),
        (f"{SRC}/standards/cli/coverage.py", f"{SRC}/standards/checks/cli/coverage.py"),
        (f"{SRC}/standards/cli/running.py", f"{SRC}/standards/checks/cli/running.py"),
        (
            f"{SRC}/standards/cli/setupcheck.py",
            f"{SRC}/standards/setup/cli/setupcheck.py",
        ),
        (
            f"{SRC}/standards/cli/settingsreview.py",
            f"{SRC}/standards/github/cli/settingsreview.py",
        ),
    ),
    edits=(
        (
            _SCOPE_IMPORT.format("repo"),
            (
                "from iglootools.standards.checks.cli.repo import"
                " family_cmds, list_cmd\n"
                "from iglootools.standards.commits import cli as commits_cli\n"
                "from iglootools.standards.github.cli.repo import apply_cmd\n"
                "from iglootools.standards.setup.cli.repo import"
                " lint_cmd as setup_lint_cmd\n"
            ),
        ),
        (
            _SCOPE_IMPORT.format("workspace"),
            (
                "from iglootools.standards.checks.cli.workspace import list_cmd\n"
                "from iglootools.standards.github.cli.workspace import apply_cmd\n"
                "from iglootools.standards.setup.cli.workspace import"
                " lint_cmd as setup_lint_cmd\n"
            ),
        ),
        (r"standards\.cli(\.| import )(coverage|running)", r"standards.checks.cli\1\2"),
        (r"standards\.cli(\.| import )setupcheck", r"standards.setup.cli\1setupcheck"),
        (
            r"standards\.cli(\.| import )settingsreview",
            r"standards.github.cli\1settingsreview",
        ),
        (r"\bchecks_cmd\b", "list_cmd"),
        (r"\blint_setup_cmd\.lint_setup_cmd\b", "setup_lint_cmd.lint_cmd"),
        (r"\blint_setup_cmd\b", "lint_cmd"),
        (r"\blint_commits_cmd\.lint_commits_cmd\b", "commits_cli.lint_cmd"),
        (r"\blint_commits_cmd\b", "lint_cmd"),
        (r"\bgithub_settings_cmd\b", "apply_cmd"),
    ),
    added=(
        *_packages("standards/checks"),
        *_packages("standards/setup"),
        *_packages("standards/github"),
        (
            f"{SRC}/standards/commits/__init__.py",
            '"""What the guidelines ask of a branch\'s commits."""\n',
        ),
    ),
    removed=(
        f"{SRC}/standards/cli/__init__.py",
        f"{SRC}/standards/cli/repo/__init__.py",
        f"{SRC}/standards/cli/workspace/__init__.py",
    ),
)

GITHUB_PACKAGES = Step(
    moves=tuple(
        (f"{root}/standards/{before}", f"{root}/standards/{after}")
        for root in (SRC, "tests")
        for before, after in (
            ("github", "githubsettings"),
            ("workflows", "githubworkflows"),
        )
    ),
    edits=(
        (r"\bstandards([./])github\b(?![./]com)", r"standards\1githubsettings"),
        (r"\bstandards([./])workflows\b", r"standards\1githubworkflows"),
    ),
)

STEPS = {
    "names": NAMES,
    "standards-cli": STANDARDS_CLI,
    "github-packages": GITHUB_PACKAGES,
}


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _edit(path: Path, step: Step) -> None:
    before = path.read_text(encoding="utf-8")
    after = before
    for pattern, replacement in step.edits:
        after = re.sub(pattern, replacement, after)
    if after != before:
        path.write_text(after, encoding="utf-8")


def main(name: str) -> None:
    """Carry out the step called *name*."""
    step = STEPS[name]
    for before, after in step.moves:
        Path(after).parent.mkdir(parents=True, exist_ok=True)
        _git("mv", before, after)
    for path, text in step.added:
        Path(path).write_text(text, encoding="utf-8")
        _git("add", path)
    if step.removed:
        _git("rm", "-q", *step.removed)
    for listed in _git("ls-files", "--", *ROOTS).splitlines():
        if Path(listed).suffix in {".py", ".md", ".yml"}:
            _edit(Path(listed), step)


if __name__ == "__main__":
    main(sys.argv[1])
