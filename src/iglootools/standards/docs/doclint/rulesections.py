"""
The rules a guidelines file states: each says why, and what checks it.

documents/guidelines.md › State the rule, then why, then the details, and Say which
check enforces the rule, or why none does.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path, PurePosixPath

from iglootools.standards.docs.doclint.markdown import (
    CODE_SPAN,
    SUBSECTION,
    Section,
    bodies,
)
from iglootools.standards.docs.doclint.model import (
    README,
    TESTING,
    DocFinding,
    DocRule,
    Docs,
    entry_file,
)

WHY = "**Why:**"


CHECKED_BY = "**Checked by:**"


NOT_CHECKED = "**Not checked:**"


NOT_CHECKED_KINDS = (
    "judgement",
    "process",
    "outside the repository",
    "not written yet",
)
"""Why no check enforces a rule: it takes judgement, it is a step of a process no file
records, it is about something outside the repository, or the check is not written."""


_NOT_CHECKED_REASON = re.compile(re.escape(NOT_CHECKED) + r"\s+([^.]*)\.")


RATIONALE = "Rationale"


EXCEPTIONS = "Exceptions"


ENTRY_RULES = frozenset({EXCEPTIONS, "Rules"})
"""The entry file's sections whose `###` headings are rules."""


RETIRES = ("**Retires when:**", "**Never retires:**")


COMMON_GUIDELINES = "guidelines/"


COMMON_NOT_RULES = frozenset({"guidelines/philosophy.md"})
"""Common's guidelines files that argue principles rather than state rules."""


def guideline_files(docs: Docs) -> list[str]:
    """
    Return the files that state rules: common's guidelines, or a project's.

    An index (`README.md` under `guidelines/`) and common's principles are not rules.
    The entry file's rules, and the testing strategy's, are the `###` headings of their
    Exceptions and Rules sections.
    """
    if docs.is_common:
        return [
            path
            for path in docs.files
            if path.startswith(COMMON_GUIDELINES)
            and PurePosixPath(path).name != README
            and path not in COMMON_NOT_RULES
        ]
    return [
        path
        for path in docs.files
        if PurePosixPath(path).name == "guidelines.md"
        or "guidelines" in PurePosixPath(path).parts[:-1]
    ]


@dataclass(frozen=True)
class RuleSection:
    """A rule of a guidelines file: its heading, and its text up to the next one."""

    path: str
    heading: str
    line: int
    body: str
    parent: str | None = None
    """The title of the `##` section a `###` heading sits in."""


def rule_sections(docs: Docs) -> list[RuleSection]:
    """
    Return every rule of the guidelines files, in order.

    A rule is a heading outside a Rationale section that has no heading under it, or
    that says why before the first one: a rule keeps its exceptions under it. Any other
    heading with headings under it is a group. In the entry file and the testing
    strategy, only the `###` headings of their Exceptions and Rules sections are rules.
    """
    entry = entry_file(docs)
    return [
        RuleSection(path, section.text, section.line, body, section.parent)
        for path in guideline_files(docs)
        for section, body in _outside_rationale(bodies(docs.files[path]))
        if (not section.has_children or WHY in body)
        and (path not in {entry, TESTING} or _is_entry_rule(section))
    ]


def _is_entry_rule(section: Section) -> bool:
    return section.level == SUBSECTION and section.parent in ENTRY_RULES


def _outside_rationale(
    sections: Sequence[tuple[Section, str]],
) -> list[tuple[Section, str]]:
    """Return *sections* without the Rationale ones and the headings under them."""

    def enclosing(level: int, found: tuple[Section, str]) -> int:
        """Return the level of the Rationale section *found* is or sits in, or 0."""
        section, _ = found
        if section.text == RATIONALE:
            return section.level
        return level if 0 < level < section.level else 0

    # The first level is the initial one, before any section. It is 0 and not None,
    # which accumulate reads as no initial value.
    _, *levels = accumulate(sections, enclosing, initial=0)
    return [found for found, level in zip(sections, levels, strict=True) if level == 0]


def check_rule_why(docs: Docs) -> list[DocFinding]:
    """Check that each rule in a guidelines file says why, under `**Why:**`."""
    return [
        DocFinding(Path(rule.path), rule.line, DocRule.RULE_WHY, rule.heading)
        for rule in rule_sections(docs)
        if WHY not in rule.body
    ]


def check_rule_checked(docs: Docs) -> list[DocFinding]:
    """
    Check that each rule names its checks, or the kind of reason none enforces it.

    A section without its `**Why:**` is left to rule-why, which reports it or is told
    it is no rule. An exception departs from a rule, and is no rule itself: one under
    the entry file's Exceptions, or one that says when it retires, wherever it is.
    """
    return [
        DocFinding(
            Path(rule.path),
            rule.line,
            DocRule.RULE_CHECKED,
            rule.heading,
            expected=", ".join(NOT_CHECKED_KINDS),
        )
        for rule in rule_sections(docs)
        if WHY in rule.body
        and rule.parent != EXCEPTIONS
        and not any(marker in rule.body for marker in RETIRES)
        and not _says_whether_checked(rule.body)
    ]


def _says_whether_checked(body: str) -> bool:
    """Whether *body* names its checks, or why none, every reason one of the kinds."""
    text = CODE_SPAN.sub("", " ".join(body.split()))
    reasons = _NOT_CHECKED_REASON.findall(text)
    return (
        (CHECKED_BY in text or bool(reasons))
        and all(reason in NOT_CHECKED_KINDS for reason in reasons)
        and text.count(NOT_CHECKED) == len(reasons)
    )


def not_checked_kind(text: str) -> str | None:
    """Return the kind *text*'s `**Not checked:**` gives, None when it gives none."""
    found = _NOT_CHECKED_REASON.search(" ".join(text.split()))
    if found is None:
        return None
    kind = str(found[1])
    return kind if kind in NOT_CHECKED_KINDS else None
