from pathlib import Path

import pytest
from typer.testing import CliRunner

from iglootools.cli import app
from iglootools.foundation.kebab import kebab
from iglootools.standards.githubworkflows.output import format_finding
from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)
from tests.conftest import track

runner = CliRunner()


@pytest.mark.parametrize("rule", list(WorkflowRule))
def test_every_rule_has_a_message_naming_it(rule: WorkflowRule) -> None:
    finding = WorkflowFinding(Path("ci.yml"), 3, rule, "subject", "expected")
    line = format_finding(finding, finding.path)
    assert line.startswith("ci.yml:3: ")
    assert line.endswith(f" [{kebab(rule)}]")


def test_finding_reads_as_path_line_message_rule() -> None:
    finding = WorkflowFinding(
        Path(".github/workflows/ci.yml"),
        1,
        WorkflowRule.WORKFLOW_NAME,
        subject="checks",
        expected="ci",
    )
    assert format_finding(finding, finding.path) == (
        ".github/workflows/ci.yml:1: name: is 'checks'; name the workflow after its "
        "file: name: ci [workflow-name]"
    )


def test_lint_fails_naming_the_rename_when_the_settings_are_still_jactionlint_s(
    git_repo: Path,
) -> None:
    track(git_repo, ".github/workflows/preflight.yml", "name: preflight\n")
    track(git_repo, ".github/jactionlint.yaml", "ignores: []\n")
    result = runner.invoke(
        app,
        ["--root", str(git_repo), "repo", "github-workflows", "lint"],
    )
    assert result.exit_code == 1
    assert "git mv .github/jactionlint.yaml .github/arbitre.yaml" in result.output
