"""
The decision log: numbered, complete, and never rewritten.

documents/architecture-decision-record.md.
"""

import re
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path

from iglootools.standards.docs.doclint.markdown import INLINE_LINK, sections
from iglootools.standards.docs.doclint.model import ADR, DocFinding, DocRule, Docs
from iglootools.standards.docs.toc import outside_fences

ADR_SECTIONS = ("Context", "Decision", "Consequences")


ADR_FIELDS = ("**Date:**", "**Status:**")


_ADR_HEADING = re.compile(r"^ADR-(\d+)\s+—\s+\S")


def adr_entries(text: str) -> list[tuple[int, int | None, str, str]]:
    """
    Return each `##` entry of a decision log: its line, number, title and text.

    The number is None for a `##` heading that is not an entry.
    """
    lines = outside_fences(text.splitlines())
    raw = text.splitlines()
    starts = [number for number, line in enumerate(lines) if line.startswith("## ")]
    return [
        (start + 1, _adr_number(title), title, "\n".join(raw[start:end]))
        for start, end in pairwise([*starts, len(raw)])
        for title in [lines[start][3:].strip()]
    ]


def _adr_number(title: str) -> int | None:
    match = _ADR_HEADING.match(title)
    return int(match[1]) if match is not None else None


def check_adr(docs: Docs) -> list[DocFinding]:
    """
    Check the decision log: numbered in order, each entry complete, none rewritten.

    Each entry has its date and status, and its Context, Decision and Consequences. An
    entry on the default branch keeps its text, but for its links' targets, which move
    with what they point at, and its status, which records a later supersession.
    """
    text = docs.files.get(ADR)
    if text is None:
        return []
    entries = [entry for entry in adr_entries(text) if entry[1] is not None]
    return [
        *(
            finding
            for expected, entry in enumerate(entries, start=1)
            for finding in _adr_shape(expected, entry)
        ),
        *_rewritten(docs, entries),
    ]


def _adr_shape(
    expected: int,
    entry: tuple[int, int | None, str, str],
) -> list[DocFinding]:
    """Return what the decision *entry*, *expected* by its number, breaks."""
    line, number, title, body = entry
    present = {section for _, section in sections(body, 3)}
    missing = [
        *([f"ADR-{expected:03}"] if number != expected else []),
        *(field for field in ADR_FIELDS if field not in body),
        *(f"### {section}" for section in ADR_SECTIONS if section not in present),
    ]
    return [
        DocFinding(Path(ADR), line, DocRule.ADR_SHAPE, title, expected=part)
        for part in missing
    ]


def _rewritten(
    docs: Docs,
    entries: Sequence[tuple[int, int | None, str, str]],
) -> list[DocFinding]:
    if docs.adr_on_default_branch is None:
        return []
    now = {number: (line, body) for line, number, _, body in entries}
    return [
        DocFinding(
            Path(ADR),
            current[0] if current is not None else 1,
            DocRule.ADR_APPEND_ONLY,
            title,
        )
        for _, number, title, body in adr_entries(docs.adr_on_default_branch)
        if number is not None
        for current in [now.get(number)]
        if current is None or _comparable(current[1]) != _comparable(body)
    ]


def _comparable(body: str) -> str:
    """
    Return *body* without what an entry may change: its status, and its links' targets.

    A link's target moves when the document or heading it points at does, which leaves
    the decision as it was recorded.
    """
    paragraphs = body.strip().split("\n\n")
    kept = "\n\n".join(p for p in paragraphs if ADR_FIELDS[1] not in p)
    return INLINE_LINK.sub(_without_target, kept)


def _without_target(link: re.Match[str]) -> str:
    start, end = link.span(1)
    offset = link.start()
    return link[0][: start - offset] + link[0][end - offset :]
