"""
Each rule's `**Checked by:**` paragraph, in common's guidelines, made from the checks.

documents/guidelines.md › Say which check enforces the rule, or why none does: each
rule names the checks that enforce it, or says why none does. In common the checks
declare the sections they enforce (iglootools.checks.registry.CHECK_RULES, and each
rule-level check's rows), so the paragraph is generated from them, after the rule's
`**Why:**` (`mise run checked-by`); in a project it is written by hand.
"""

import textwrap
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from iglootools.docs.doclint import CHECKED_BY, WHY, Docs, RuleSection, rule_sections
from iglootools.docs.toc import outside_fences
from iglootools.rules import Rule

WIDTH = 80
"""rumdl's, which rewraps the prose to it."""


@dataclass(frozen=True)
class Enforcer:
    """A check's task, and the codes of its findings for the rule, if it has codes."""

    task: str
    codes: tuple[str, ...] = ()

    def label(self) -> str:
        """Return how the paragraph names it: `` `lint-setup` (`bare-tool`) ``."""
        if not self.codes:
            return f"`{self.task}`"
        return f"`{self.task}` ({', '.join(f'`{code}`' for code in self.codes)})"


def paragraph(enforcers: Sequence[Enforcer]) -> list[str]:
    """Return the `**Checked by:**` paragraph naming *enforcers*, wrapped."""
    text = f"{CHECKED_BY} {', '.join(e.label() for e in enforcers)}."
    return textwrap.wrap(
        text,
        WIDTH,
        break_long_words=False,
        break_on_hyphens=False,
    )


def regenerate(
    docs: Docs,
    enforcers: Mapping[Rule, Sequence[Enforcer]],
) -> dict[str, str]:
    """
    Return each guidelines file of *docs*, each rule's paragraph as *enforcers* say.

    A rule *enforcers* lacks loses its paragraph. The paragraph follows the rule's
    `**Why:**` paragraph, or its heading when it has none.
    """
    by_path: dict[str, list[RuleSection]] = {}
    for rule in rule_sections(docs):
        by_path.setdefault(rule.path, []).append(rule)
    return {
        path: _rewritten(docs.files[path], rules, enforcers)
        for path, rules in by_path.items()
    }


def _rewritten(
    text: str,
    rules: Sequence[RuleSection],
    enforcers: Mapping[Rule, Sequence[Enforcer]],
) -> str:
    lines = text.split("\n")
    for rule in reversed(rules):
        start = rule.line
        end = start + len(rule.body.split("\n"))
        wanted = enforcers.get(Rule(PurePosixPath(rule.path), rule.heading), ())
        lines[start:end] = _with_paragraph(lines[start:end], wanted)
    return "\n".join(lines)


def _with_paragraph(body: list[str], enforcers: Sequence[Enforcer]) -> list[str]:
    """
    Return *body* with *enforcers* in its `**Checked by:**` paragraph, or none.

    Lines are looked for outside fenced code, so an example rule in a fence is left
    as written.
    """
    kept = _without(body, CHECKED_BY)
    if not enforcers:
        return kept
    why = _opening(kept, WHY)
    after = _paragraph_end(kept, why) if why is not None else 0
    return [*kept[:after], "", *paragraph(enforcers), *kept[after:]]


def _opening(body: list[str], opening: str) -> int | None:
    """Return the index of the first line outside a fence that opens with *opening*."""
    visible = outside_fences(body)
    return next((i for i, line in enumerate(visible) if line.startswith(opening)), None)


def _without(body: list[str], opening: str) -> list[str]:
    """Return *body* less the paragraph opening with *opening*, and its blank line."""
    start = _opening(body, opening)
    if start is None:
        return body
    end = _paragraph_end(body, start)
    if start > 0 and not body[start - 1].strip():
        start -= 1
    return [*body[:start], *body[end:]]


def _paragraph_end(body: list[str], start: int) -> int:
    """Return the index of the line after the paragraph that starts at *start*."""
    end = start
    while end < len(body) and body[end].strip():
        end += 1
    return end
