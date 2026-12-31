"""
The comments that silence one finding of an iglootools lint, with the reason why.

The workflow rules, the project setup rules and the documentation rules read the same
comment, after `#` in a file whose syntax has `#` comments, after `//` in JSON with
comments, and in an HTML comment in Markdown:

    name: renovate-mise-lock  # iglootools: ignore=manual-dispatch <reason>
    <!-- iglootools: ignore=rule-why <reason> -->

A comment at the end of a line covers that line; one alone on its line covers the
line under it. A comment naming no rule of the lint, or giving no reason, silences
nothing and is itself a finding, so a departure never goes unexplained.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum

from iglootools.foundation.kebab import kebab

_IGNORE = re.compile(
    r"(?:#|<!--|//)\s*iglootools:\s*ignore=(?P<rule>[\w-]+)(?P<reason>.*?)\s*(?:-->)?\s*$",
)
_ALONE = ("#", "<!--", "//")


@dataclass(frozen=True)
class Ignore:
    """An ignore comment: where it is, the rule it names, its reason, what it covers."""

    line: int
    rule: str
    reason: str
    covers: int


def find(lines: Sequence[str]) -> list[Ignore]:
    """Find the ignore comments in *lines*, each with the line (1-based) it covers."""
    return [
        Ignore(
            line=number,
            rule=match["rule"],
            reason=match["reason"].strip(),
            covers=number + 1 if text.lstrip().startswith(_ALONE) else number,
        )
        for number, text in enumerate(lines, start=1)
        if (match := _IGNORE.search(text)) is not None
    ]


def is_valid(ignore: Ignore, rules: Collection[StrEnum]) -> bool:
    """Whether *ignore* names one of *rules* and gives a reason."""
    return ignore.rule in map(kebab, rules) and bool(ignore.reason)


def silences(
    ignores: Sequence[Ignore],
    rule: StrEnum,
    line: int,
    rules: Collection[StrEnum],
) -> bool:
    """Whether a valid comment among *ignores* silences *rule* at *line*."""
    return any(
        is_valid(ignore, rules) and ignore.rule == kebab(rule) and ignore.covers == line
        for ignore in ignores
    )


def invalid(ignores: Sequence[Ignore], rules: Collection[StrEnum]) -> list[Ignore]:
    """Return the comments among *ignores* that name no rule, or give no reason."""
    return [ignore for ignore in ignores if not is_valid(ignore, rules)]
