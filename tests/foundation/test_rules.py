from pathlib import Path

import pytest

from iglootools.foundation import rules
from iglootools.foundation.rules import Rule
from iglootools.standards.checks.ruletable import CHECK_RULES

_ROOT = Path(__file__).parents[2]
_CITED = [value for value in vars(rules).values() if isinstance(value, Rule)]


@pytest.mark.parametrize("rule", _CITED, ids=lambda rule: rule.heading)
def test_every_cited_heading_is_in_its_document(rule: Rule) -> None:
    headings = {
        line.lstrip("#").strip()
        for line in (_ROOT / rule.document).read_text(encoding="utf-8").splitlines()
        if line.startswith("#")
    }
    assert rule.heading in headings


@pytest.mark.parametrize(
    "rule",
    sorted({rule for cited in CHECK_RULES.values() for rule in cited}, key=str),
    ids=lambda rule: rule.heading,
)
def test_every_section_a_check_enforces_is_in_its_document(rule: Rule) -> None:
    test_every_cited_heading_is_in_its_document(rule)
