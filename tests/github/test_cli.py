from pathlib import Path

import pytest

from iglootools.github.cli import format_finding, tidy_checkout
from iglootools.github.workflowrules import WorkflowFinding, WorkflowRule
from tests.conftest import commit, git

ROOT = Path("/repo")


@pytest.mark.parametrize("rule", list(WorkflowRule))
def test_every_rule_has_a_message_naming_it(rule: WorkflowRule) -> None:
    finding = WorkflowFinding(Path("ci.yml"), 3, rule, "subject", "expected")
    line = format_finding(finding, ROOT)
    assert line.startswith("ci.yml:3: ")
    assert line.endswith(f" [{rule}]")


def test_finding_reads_as_path_line_message_rule() -> None:
    finding = WorkflowFinding(
        Path(".github/workflows/ci.yml"),
        1,
        WorkflowRule.WORKFLOW_NAME,
        subject="checks",
        expected="ci",
    )
    assert format_finding(finding, ROOT) == (
        ".github/workflows/ci.yml:1: name: is 'checks'; name the workflow after its "
        "file: name: ci [workflow-name]"
    )


def test_tidying_a_worktree_fast_forwards_the_base_and_says_how_to_remove_it(
    clone: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = clone.parent / "worktree"
    git(clone, "worktree", "add", "-q", "-b", "docs/x", str(path), "origin/main")
    commit(path, "change")
    git(path, "push", "-q", "-u", "origin", "docs/x")
    git(clone, "fetch", "-q", "origin", "docs/x")
    git(
        clone.parent / "origin.git",
        "update-ref",
        "refs/heads/main",
        "refs/heads/docs/x",
    )
    tidy_checkout(path, "docs/x", "main")
    out = capsys.readouterr().out
    assert "Detached this worktree at origin/main" in out
    assert "Deleted the local docs/x." in out
    assert ": fast-forwarded main." in out
    assert f"git worktree remove {path.resolve()}" in out
    assert git(clone, "rev-parse", "main") == git(clone, "rev-parse", "origin/main")
