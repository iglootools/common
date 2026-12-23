from pathlib import Path

import pytest

from iglootools import rules
from iglootools.rules import Rule

_ROOT = Path(__file__).parent.parent
_CITED = [value for value in vars(rules).values() if isinstance(value, Rule)]


@pytest.mark.parametrize("rule", _CITED, ids=lambda rule: rule.heading)
def test_every_cited_heading_is_in_its_document(rule: Rule) -> None:
    headings = {
        line.lstrip("#").strip()
        for line in (_ROOT / rule.document).read_text(encoding="utf-8").splitlines()
        if line.startswith("#")
    }
    assert rule.heading in headings
