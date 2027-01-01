import re
from enum import StrEnum
from pathlib import Path, PurePosixPath

import pytest

from iglootools.common.guidelines import ruletables
from iglootools.foundation.rules import CodeRow, Rule
from iglootools.standards.commits.lint import CommitRule
from iglootools.standards.commits.ruletable import COMMIT_RULE_ROWS
from iglootools.standards.docs.doclint.model import DocRule
from iglootools.standards.docs.ruletable import DOC_RULE_ROWS
from iglootools.standards.githubworkflows.ruletable import WORKFLOW_RULE_ROWS
from iglootools.standards.githubworkflows.workflowrules.model import WorkflowRule
from iglootools.standards.python.codelint import CodeRule
from iglootools.standards.python.ruletable import CODE_RULE_ROWS
from iglootools.standards.setup.findings import SetupRule
from iglootools.standards.setup.ruletable import SETUP_RULE_ROWS

_ROOT = Path(__file__).resolve().parents[3]

_TABLES: list[tuple[type[StrEnum], tuple[CodeRow, ...], frozenset[StrEnum]]] = [
    (SetupRule, SETUP_RULE_ROWS, frozenset({SetupRule.INVALID_IGNORE})),
    (CommitRule, COMMIT_RULE_ROWS, frozenset()),
    (DocRule, DOC_RULE_ROWS, frozenset({DocRule.INVALID_IGNORE})),
    (WorkflowRule, WORKFLOW_RULE_ROWS, frozenset({WorkflowRule.INVALID_IGNORE})),
    (
        CodeRule,
        CODE_RULE_ROWS,
        frozenset({CodeRule.INVALID_IGNORE, CodeRule.SYNTAX_ERROR}),
    ),
]
"""Each rule-level check's codes, its rows, and its codes about the check itself."""

_ROWS = [row for _, rows, _ in _TABLES for row in rows]


@pytest.mark.parametrize(
    ("codes", "rows", "meta"),
    _TABLES,
    ids=lambda value: value.__name__ if isinstance(value, type) else "",
)
def test_every_rule_code_is_in_exactly_one_row(
    codes: type[StrEnum],
    rows: tuple[CodeRow, ...],
    meta: frozenset[StrEnum],
) -> None:
    listed = [code for row in rows for code in row.codes]
    assert sorted(listed) == sorted(set(codes) - meta)


@pytest.mark.parametrize("row", _ROWS, ids=lambda row: str(row.codes[0]))
def test_every_row_links_each_of_its_rules_once(row: CodeRow) -> None:
    assert row.rules
    placeholders = re.findall(r"\(\{(\d+)\}\)", row.note)
    assert sorted(int(index) for index in placeholders) == list(range(len(row.rules)))


@pytest.mark.parametrize(
    "rule",
    sorted({rule for row in _ROWS for rule in row.rules}, key=str),
    ids=lambda rule: rule.heading,
)
def test_every_rule_of_a_row_is_a_heading_of_its_document(rule: Rule) -> None:
    headings = {
        line.lstrip("#").strip()
        for line in (_ROOT / rule.document).read_text(encoding="utf-8").splitlines()
        if line.startswith("#")
    }
    assert rule.heading in headings


class TestFormatRuleTable:
    _DOCUMENT = PurePosixPath("guidelines/coding/git.md")
    _ROW = CodeRow(
        (CommitRule.CONVENTIONAL_COMMIT,),
        (
            Rule(_DOCUMENT, "Write the subject"),
            Rule(PurePosixPath("guidelines/philosophy.md"), "Why"),
        ),
        "[Subject]({0}), [why]({1})",
    )

    def test_links_point_at_the_rules_from_the_document(self) -> None:
        assert ruletables.format_note(self._ROW, self._DOCUMENT) == (
            "[Subject](#write-the-subject), [why](../philosophy.md#why)"
        )

    def test_lines_after_the_marker_take_the_indent_but_blank_ones(self) -> None:
        table = ruletables.format_rule_table([self._ROW], self._DOCUMENT, "  ")
        assert table.split("\n") == [
            ruletables.BEGIN_MARKER,
            "",
            "  | Rule | Checks |",
            "  |---|---|",
            (
                "  | `conventional-commit` | [Subject](#write-the-subject), "
                "[why](../philosophy.md#why) |"
            ),
            "",
            f"  {ruletables.END_MARKER}",
        ]


class TestIndentOf:
    def test_is_the_marker_lines_indentation(self) -> None:
        document = f"- item\n\n  {ruletables.BEGIN_MARKER}\n"
        assert ruletables.indent_of(document) == "  "

    def test_is_empty_without_the_marker(self) -> None:
        assert not ruletables.indent_of("no marker")
