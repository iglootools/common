"""Read a Markdown file's headings and links, outside its code."""

import re
from dataclasses import dataclass
from itertools import accumulate, pairwise

from iglootools.standards.docs.toc import headings, outside_fences

SECTION = 2
"""The level of a section heading, `##`."""


SUBSECTION = 3


CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")


INLINE_LINK = re.compile(
    r"!?\[(?:[^\]\\]|\\.)*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+\"[^\"]*\")?\s*\)",
)


_REFERENCE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")


SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


_HTML_ANCHOR = re.compile(r"<a\s+(?:id|name)=\"([^\"]+)\"")


def sections(text: str, level: int = 2) -> list[tuple[int, str]]:
    """Return each heading of *level*, outside code, with its line (1-based)."""
    marker = "#" * level + " "
    return [
        (number, line[len(marker) :].strip())
        for number, line in enumerate(outside_fences(text.splitlines()), start=1)
        if line.startswith(marker)
    ]


@dataclass(frozen=True)
class Section:
    """A heading, and where it sits."""

    level: int
    text: str
    line: int
    parent: str | None
    """The title of the `##` section a `###` heading sits in."""
    has_children: bool


def bodies(text: str) -> list[tuple[Section, str]]:
    """Return each heading of level 2 or more, with the text up to the next heading."""
    lines = outside_fences(text.splitlines())
    found = [
        (number, *heading)
        for number, line in enumerate(lines)
        if (heading := _heading(line)) is not None
    ]
    # The `##` title each heading sits under: the last one met.
    parents = accumulate(
        (title if level == SECTION else None for _, level, title in found),
        lambda parent, title: parent if title is None else title,
    )
    # A heading past the last, of no level, ends the last section.
    end = (len(lines), 0, "")
    return [
        (
            Section(
                level=level,
                text=title,
                line=number + 1,
                parent=parent if level > SECTION else None,
                has_children=next_level > level,
            ),
            "\n".join(lines[number + 1 : next_number]),
        )
        for ((number, level, title), (next_number, next_level, _)), parent in zip(
            pairwise([*found, end]),
            parents,
            strict=True,
        )
        if level >= SECTION
    ]


def _heading(line: str) -> tuple[int, str] | None:
    match = re.match(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", line)
    return (len(match[1]), str(match[2])) if match is not None else None


def without_code_spans(line: str) -> str:
    """Return *line* with a space for each character of its code spans."""
    return CODE_SPAN.sub(lambda match: " " * len(match[0]), line)


def link_targets(text: str) -> list[tuple[int, str]]:
    """Return every link target outside code, with its line (1-based)."""
    return [
        (number, target.strip("<>"))
        for number, line in enumerate(outside_fences(text.splitlines()), start=1)
        for target in _line_targets(without_code_spans(line))
    ]


def _line_targets(line: str) -> list[str]:
    reference = _REFERENCE.match(line)
    return [
        *(match[1] for match in INLINE_LINK.finditer(line)),
        *([reference[1]] if reference is not None else []),
    ]


def anchors(text: str) -> set[str]:
    """Return the anchors a Markdown file offers: its headings' and its HTML ones."""
    return {heading.anchor for heading in headings(text)} | {
        str(anchor) for anchor in _HTML_ANCHOR.findall(text)
    }
