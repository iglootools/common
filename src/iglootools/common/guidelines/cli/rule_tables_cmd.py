"""The `iglootools common guidelines rule-tables` command."""

from pathlib import PurePosixPath

import typer

from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.common.guidelines import (
    ruletables,
)
from iglootools.common.guidelines.cli.app import app
from iglootools.common.guidelines.cli.sections import Section, regenerate_section
from iglootools.foundation import rules
from iglootools.foundation.rules import CodeRow
from iglootools.standards.commits.ruletable import COMMIT_RULE_ROWS
from iglootools.standards.docs.cliwiring import (
    CHECK_OPTION,
)
from iglootools.standards.docs.ruletable import DOC_RULE_ROWS
from iglootools.standards.githubworkflows.ruletable import WORKFLOW_RULE_ROWS
from iglootools.standards.python.ruletable import CODE_RULE_ROWS
from iglootools.standards.setup.ruletable import SETUP_RULE_ROWS

_RULE_TABLES: tuple[tuple[PurePosixPath, tuple[CodeRow, ...]], ...] = (
    (PurePosixPath("guidelines/project-setup/iglootools-cli.md"), SETUP_RULE_ROWS),
    (PurePosixPath("guidelines/coding/git.md"), COMMIT_RULE_ROWS),
    (PurePosixPath("guidelines/documentation/layout.md"), DOC_RULE_ROWS),
    (PurePosixPath("guidelines/project-setup/workflows.md"), WORKFLOW_RULE_ROWS),
    (PurePosixPath("guidelines/project-setup/python-tooling.md"), CODE_RULE_ROWS),
)
"""Each rule-level check's table: the guideline it is in, and its rows."""


@app.command("rule-tables", epilog=rules_epilog(rules.CHECK_HOLDS_THE_RULE))
def rule_tables_cmd(
    ctx: typer.Context,
    *,
    check: CHECK_OPTION = False,
) -> None:
    """
    Regenerate the rule tables of the rule-level checks (in common only).

    The tables of lint-setup, lint-commits, docs lint, github-workflows lint and python
    lint, one row per rule code, from the rows each check declares beside its rules,
    so the code names the section each rule enforces.
    """
    root = invocation(ctx).root
    for document, rows in _RULE_TABLES:
        path = root / document
        indent = (
            ruletables.indent_of(path.read_text(encoding="utf-8"))
            if path.is_file()
            else ""
        )
        regenerate_section(
            root,
            document,
            ruletables.format_rule_table(rows, document, indent),
            Section(
                "rule table",
                "iglootools common guidelines rule-tables",
                ruletables.BEGIN_MARKER,
                ruletables.END_MARKER,
            ),
            check=check,
        )
