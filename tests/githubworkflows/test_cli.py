from pathlib import Path

import pytest

from iglootools.githubworkflows.cli import format_finding
from iglootools.githubworkflows.workflowrules import WorkflowFinding, WorkflowRule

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
