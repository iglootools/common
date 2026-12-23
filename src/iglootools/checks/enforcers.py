"""
Which checks enforce each section of common's guidelines, for their `**Checked by:**`.

Two sources say: CHECK_RULES, for a lint and a generator's lint, and the rows of each
rule-level check. A formatter, a lock and a test suite are left out: a
formatter's lint already names the rule, and a test suite holds the project's code to
its own tests, not to a guideline.
"""

from iglootools.checks.registry import CHECK_RULES, Family, task_name
from iglootools.docs.ruletable import DOC_RULE_ROWS
from iglootools.git.ruletable import COMMIT_RULE_ROWS
from iglootools.githubworkflows.ruletable import WORKFLOW_RULE_ROWS
from iglootools.projectsetup.ruletable import SETUP_RULE_ROWS
from iglootools.python.ruletable import CODE_RULE_ROWS
from iglootools.rules import CodeRow, Rule

ROW_TASKS: tuple[tuple[str, tuple[CodeRow, ...]], ...] = (
    (task_name(Family.LINT, "setup"), SETUP_RULE_ROWS),
    (task_name(Family.LINT, "commits"), COMMIT_RULE_ROWS),
    (task_name(Family.LINT, "docs"), DOC_RULE_ROWS),
    (task_name(Family.LINT, "github-actions"), WORKFLOW_RULE_ROWS),
    (task_name(Family.LINT, "python"), CODE_RULE_ROWS),
)
"""Each rule-level check's task, and its rows."""


def enforcers() -> dict[Rule, list[str]]:
    """Return the tasks of the checks enforcing each section, in order of name."""
    tasks: dict[Rule, set[str]] = {}
    for (family, name), cited in CHECK_RULES.items():
        if family in {Family.LINT, Family.GEN}:
            for rule in cited:
                tasks.setdefault(rule, set()).add(task_name(Family.LINT, name))
    for task, rows in ROW_TASKS:
        for row in rows:
            for rule in row.rules:
                tasks.setdefault(rule, set()).add(task)
    return {rule: sorted(found) for rule, found in tasks.items()}
