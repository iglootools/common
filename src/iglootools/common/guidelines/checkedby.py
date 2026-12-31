"""
Each rule's check line, in common's guidelines, made from the checks.

documents/guidelines.md › Say which check enforces the rule, or why none does: after its
`**Why:**`, each rule has one line naming the checks that enforce it (`**Checked
by:**`), the kind of reason none does (`**Not checked:**`), or both. In common the
checks declare the sections they enforce
(iglootools.standards.checks.ruletable.CHECK_RULES, and each rule-level check's rows),
so the `**Checked by:**` part is generated from them
(`iglootools common guidelines checked-by`), and the `**Not checked:**` part, written
by hand, is kept; in a project both are written by hand.
"""

import textwrap
from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath

from iglootools.foundation.rules import Rule
from iglootools.standards.docs.doclint.model import Docs
from iglootools.standards.docs.doclint.rulesections import (
    CHECKED_BY,
    NOT_CHECKED,
    WHY,
    RuleSection,
    not_checked_kind,
    rule_sections,
)
from iglootools.standards.docs.toc import outside_fences

WIDTH = 80
"""rumdl's, which rewraps the prose to it."""


def check_line(tasks: Sequence[str], kind: str | None) -> list[str]:
    """Return the line naming *tasks* and the *kind* of what they leave, wrapped."""
    parts = [
        *(
            [f"{CHECKED_BY} {', '.join(f'`{task}`' for task in tasks)}."]
            if tasks
            else []
        ),
        *([f"{NOT_CHECKED} {kind}."] if kind is not None else []),
    ]
    return textwrap.wrap(
        " ".join(parts),
        WIDTH,
        break_long_words=False,
        break_on_hyphens=False,
    )


def regenerate(
    docs: Docs,
    enforcers: Mapping[Rule, Sequence[str]],
) -> dict[str, str]:
    """
    Return each guidelines file of *docs*, each rule's check line as *enforcers* say.

    The line follows the rule's `**Why:**` paragraph, or its heading when it has none,
    and keeps the `**Not checked:**` kind the rule had. A rule *enforcers* lacks, with
    no such kind, loses the line.
    """
    rules = rule_sections(docs)
    return {
        path: _rewritten(
            docs.files[path],
            [rule for rule in rules if rule.path == path],
            enforcers,
        )
        for path in dict.fromkeys(rule.path for rule in rules)
    }


def _rewritten(
    text: str,
    rules: Sequence[RuleSection],
    enforcers: Mapping[Rule, Sequence[str]],
) -> str:
    lines = text.split("\n")
    for rule in reversed(rules):
        start = rule.line
        end = start + len(rule.body.split("\n"))
        wanted = enforcers.get(Rule(PurePosixPath(rule.path), rule.heading), ())
        lines[start:end] = _with_line(lines[start:end], wanted)
    return "\n".join(lines)


def _with_line(body: list[str], tasks: Sequence[str]) -> list[str]:
    """
    Return *body* with its check line naming *tasks*, and the kind it had.

    A rule that had `**Checked by:**` and `**Not checked:**` as two paragraphs gets
    them as one line.

    Lines are looked for outside fenced code, so an example rule in a fence is left
    as written.
    """
    kind: str | None = None
    kept: list[str] = body
    while (start := _opening(kept, (CHECKED_BY, NOT_CHECKED))) is not None:
        end = _paragraph_end(kept, start)
        kind = not_checked_kind(" ".join(kept[start:end])) or kind
        if start > 0 and not kept[start - 1].strip():
            start -= 1
        kept = [*kept[:start], *kept[end:]]
    line = check_line(tasks, kind)
    if not line:
        return kept
    why = _opening(kept, (WHY,))
    after = _paragraph_end(kept, why) if why is not None else 0
    return [*kept[:after], "", *line, *kept[after:]]


def _opening(body: list[str], openings: tuple[str, ...]) -> int | None:
    """Return the index of the first line outside a fence opening with *openings*."""
    visible = outside_fences(body)
    return next(
        (i for i, line in enumerate(visible) if line.startswith(openings)),
        None,
    )


def _paragraph_end(body: list[str], start: int) -> int:
    """Return the index of the line after the paragraph that starts at *start*."""
    end = start
    while end < len(body) and body[end].strip():
        end += 1
    return end
