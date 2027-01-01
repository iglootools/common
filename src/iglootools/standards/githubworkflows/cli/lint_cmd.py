"""The `iglootools repo github-workflows lint` command."""

import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, relative_path
from iglootools.foundation import rules
from iglootools.standards.githubworkflows import lint, workflowfacts
from iglootools.standards.githubworkflows.cli.app import app
from iglootools.standards.githubworkflows.output import format_finding
from iglootools.standards.githubworkflows.workflowrules import (
    check as workflowrules_check,
    listing,
    shared,
)
from iglootools.standards.githubworkflows.workflowrules.model import WorkflowFinding

_ARBITRE_MISSING = 'arbitre not found. Pin it in mise.toml: arbitre = "3.1.0".'


@app.command("lint", epilog=rules_epilog(rules.LINT_WORKFLOWS))
def lint_cmd(ctx: typer.Context) -> None:
    """
    Lint workflows, Dependabot config and actions, then the iglootools rules.

    Lints with arbitre, under the shared settings and the project's
    .github/arbitre.yaml, the .yml and .yaml files under .github/workflows/ (with
    shellcheck on each run: script), .github/dependabot.yml, every composite action
    and the Actions lock file. Then checks the workflows against the rules of
    workflows.md arbitre has no check for, and that docs/continuous-integration.md
    lists every workflow. Fails when shellcheck is
    missing rather than skipping it, as arbitre alone would, and while the project's
    settings are still at .github/jactionlint.yaml, which this would otherwise skip.
    """
    root = invocation(ctx).root
    files = lint.arbitre_files(root)
    if not files:
        say("No workflows, Dependabot config or actions to lint.")
        return
    if (root / lint.LEGACY_PROJECT_CONFIG).is_file():
        warn(
            f"{lint.LEGACY_PROJECT_CONFIG} is jactionlint's; arbitre reads"
            f" {lint.PROJECT_CONFIG}. Rename it:"
            f" git mv {lint.LEGACY_PROJECT_CONFIG} {lint.PROJECT_CONFIG}",
        )
        raise typer.Exit(1)
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        warn('shellcheck not found. Pin it in mise.toml: shellcheck = "0.11.0".')
        raise typer.Exit(1)
    say(f"Linting {len(files)} file(s) with arbitre")
    status = _run_arbitre(root, files, shellcheck)
    workflows = [path for path in files if lint.is_workflow(path)]
    findings = _check_workflows_or_exit(root, workflows) if workflows else []
    for finding in findings:
        say(format_finding(finding, relative_path(root / finding.path, root)))
    match (status, findings):
        case (0, []):
            pass
        case (0, _):
            raise typer.Exit(1)
        case _:
            raise typer.Exit(status)


def _run_arbitre(root: Path, files: Sequence[Path], shellcheck: str) -> int:
    project_config = root / lint.PROJECT_CONFIG
    with tempfile.TemporaryDirectory() as scratch:
        config = Path(scratch, "arbitre.yaml")
        config.write_text(
            lint.compose_config(
                lint.SHARED_CONFIG,
                project_config if project_config.is_file() else None,
            ),
            encoding="utf-8",
        )
        try:
            return lint.run_in(
                lint.arbitre_command(files, shellcheck, config),
                root,
            )
        except FileNotFoundError:
            warn(_ARBITRE_MISSING)
            raise typer.Exit(1) from None


def _check_workflows_or_exit(
    root: Path,
    workflows: Sequence[Path],
) -> list[WorkflowFinding]:
    try:
        facts = workflowfacts.load_workflows(root, workflows)
    except FileNotFoundError:
        warn(_ARBITRE_MISSING)
        raise typer.Exit(1) from None
    except workflowfacts.WorkflowFactsError as error:
        warn(f"Could not read the workflows' facts: {error.stderr.strip()}")
        raise typer.Exit(1) from None
    doc_path = lint.listing_document(root)
    doc = root / doc_path
    return [
        *(
            finding
            for workflow in facts
            for finding in workflowrules_check.check_workflow(
                workflow,
                uses_uv=(root / "uv.lock").is_file(),
            )
        ),
        *shared.check_shared_workflows(
            facts,
            uses_uv=(root / "uv.lock").is_file(),
            locks_mise=(root / "mise.lock").is_file(),
        ),
        *listing.check_listing(
            workflows,
            doc_path,
            doc.read_text(encoding="utf-8") if doc.is_file() else None,
        ),
    ]
