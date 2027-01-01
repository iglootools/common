"""
Which checks enforce each section of common's guidelines, for their `**Checked by:**`.

Two sources say: CHECK_RULES, for a lint and a generator's lint, and the rows of each
rule-level check. A formatter, a lock and a test suite are left out: a
formatter's lint already names the rule, and a test suite holds the project's code to
its own tests, not to a guideline.
"""

from iglootools.foundation.rules import CodeRow, Rule
from iglootools.standards.checks.model import Family, task_name
from iglootools.standards.checks.ruletable import CHECK_RULES
from iglootools.standards.commits.ruletable import COMMIT_RULE_ROWS
from iglootools.standards.docs.ruletable import DOC_RULE_ROWS
from iglootools.standards.githubworkflows.ruletable import WORKFLOW_RULE_ROWS
from iglootools.standards.python.ruletable import CODE_RULE_ROWS
from iglootools.standards.setup.ruletable import SETUP_RULE_ROWS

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
    cited = [
        *(
            (rule, task_name(Family.LINT, name))
            for (family, name), rules in CHECK_RULES.items()
            if family in {Family.LINT, Family.GEN}
            for rule in rules
        ),
        *(
            (rule, task)
            for task, rows in ROW_TASKS
            for row in rows
            for rule in row.rules
        ),
    ]
    return {
        rule: sorted({task for cited_rule, task in cited if cited_rule == rule})
        for rule in dict.fromkeys(rule for rule, _ in cited)
    }
