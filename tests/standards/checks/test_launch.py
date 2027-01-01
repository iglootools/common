import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from iglootools.standards.checks.launch import checks_launch
from iglootools.workspace.run import Launch, RunOutcome, RunReason, RunReasonKind

OWN = ("mise", "exec", "--", "uv", "run", "--no-sync", "iglootools", "repo", "checks")
LISTING = """\
  types                lint-types               Type-check the Python with ty
  fmt                  (group)                  fmt-ruff, fmt-dprint
"""


def _locking(root: Path) -> Path:
    lock = '[[package]]\nname = "iglootools"\n'
    (root / "uv.lock").write_text(lock, encoding="utf-8")
    return root


def _launch(args: Sequence[str], *, check: str | None, status: int = 0) -> Launch:
    def listing(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        assert tuple(command) == (*OWN, args[0], "--list")
        return subprocess.CompletedProcess(command, status, LISTING, "broken settings")

    return checks_launch(args, run=listing, check=check)


def test_a_family_runs_through_the_iglootools_the_project_locks(tmp_path: Path) -> None:
    launch = _launch(["preflight", "--quick"], check=None)
    assert launch(_locking(tmp_path)) == (*OWN, "preflight", "--quick")


@pytest.mark.parametrize("check", ["types", "fmt"])
def test_a_check_or_group_the_project_has_is_run(tmp_path: Path, check: str) -> None:
    launch = _launch(["lint", check], check=check)
    assert launch(_locking(tmp_path)) == (*OWN, "lint", check)


def test_a_project_without_the_check_has_nothing_to_run(tmp_path: Path) -> None:
    launch = _launch(["lint", "eslint"], check="eslint")
    reason = RunReason(RunReasonKind.NO_SUCH_CHECK, subject="lint eslint")
    assert launch(_locking(tmp_path)) == reason
    assert reason.outcome == RunOutcome.SKIPPED


def test_a_project_whose_checks_cannot_be_listed_fails(tmp_path: Path) -> None:
    launch = _launch(["lint", "types"], check="types", status=2)
    reason = RunReason(RunReasonKind.CHECKS_UNLISTED, error="broken settings")
    assert launch(_locking(tmp_path)) == reason
    assert reason.outcome == RunOutcome.FAILED


def test_a_project_without_iglootools_has_nothing_to_run(tmp_path: Path) -> None:
    launch = _launch(["lint"], check=None)
    assert launch(tmp_path) == RunReason(RunReasonKind.NO_IGLOOTOOLS)
