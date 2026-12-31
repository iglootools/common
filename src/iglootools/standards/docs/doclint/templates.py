"""
The sections of the documents that follow a template, and their order.

documents/agents-md.md, documents/guidelines.md and documents/testing.md; layout.md for
CONTRIBUTING.md.
"""

import posixpath
import re
from collections.abc import Sequence
from itertools import accumulate
from pathlib import Path
from urllib.parse import unquote

from iglootools.standards.docs.doclint.markdown import (
    SCHEME,
    SUBSECTION,
    bodies,
    link_targets,
    sections,
    without_code_spans,
)
from iglootools.standards.docs.doclint.model import (
    AGENTS_MD,
    CONTRIBUTING,
    TESTING,
    DocFinding,
    DocRule,
    Docs,
    entry_file,
)
from iglootools.standards.docs.doclint.rulesections import EXCEPTIONS, RETIRES, WHY
from iglootools.standards.docs.toc import outside_fences

AGENTS_SECTIONS = ("Commands", "Guidelines", "Where things are")


CONTRIBUTING_SECTIONS = (
    "Getting started",
    "Guidelines",
    "Understanding the code",
    "Reference",
)


ENTRY_SECTIONS = (
    "Area conventions",
    "Out of scope",
    "Exceptions",
    "Rules",
    "Documentation",
)
"""The sections of a guidelines entry file, in their order (documents/guidelines.md)."""


TESTING_SECTIONS = (
    "Suites",
    "Building blocks",
    "Rules",
    "Patches",
    "Known gaps",
    "Manual testing",
)
"""The sections of the testing strategy, in their order (documents/testing.md)."""


AGENTS_MD_MAX_LINES = 80
"""Two screens: longer, and an index has become a manual (documents/agents-md.md)."""


_OVERRIDES = re.compile(r"\bOverrides\s+\[")


_IMPORT = re.compile(r"(?:^|\s)@[\w.~/-]*\w")


def _order(
    path: str,
    found: Sequence[tuple[int, str]],
    template: Sequence[str],
) -> list[DocFinding]:
    """Report each template section found out of the template's order."""
    known = [(line, title) for line, title in found if title in template]
    positions = [template.index(title) for _, title in known]
    return [
        DocFinding(
            Path(path),
            line,
            DocRule.TEMPLATE_SECTIONS,
            title,
            expected=" › ".join(template),
        )
        for (line, title), position, highest in zip(
            known,
            positions,
            accumulate(positions, max),
            strict=True,
        )
        if position < highest
    ]


def check_agents_md(docs: Docs) -> list[DocFinding]:
    """Check AGENTS.md's sections, its length, and that it imports nothing."""
    text = docs.files.get(AGENTS_MD)
    if text is None:
        return []
    found = sections(text)
    titles = {title for _, title in found}
    lines = text.splitlines()
    visible = outside_fences(lines)
    return [
        *(
            DocFinding(
                Path(AGENTS_MD),
                1,
                DocRule.TEMPLATE_SECTIONS,
                section,
                expected=" › ".join(AGENTS_SECTIONS),
            )
            for section in AGENTS_SECTIONS
            if section not in titles
        ),
        *_order(AGENTS_MD, found, AGENTS_SECTIONS),
        *(
            [
                DocFinding(
                    Path(AGENTS_MD),
                    len(lines),
                    DocRule.AGENTS_MD_SIZE,
                    str(len(lines)),
                    expected=str(AGENTS_MD_MAX_LINES),
                ),
            ]
            if len(lines) > AGENTS_MD_MAX_LINES
            else []
        ),
        *(
            DocFinding(
                Path(AGENTS_MD),
                number,
                DocRule.AGENTS_MD_IMPORT,
                match[0].strip(),
            )
            for number, line in enumerate(visible, start=1)
            for match in _IMPORT.finditer(without_code_spans(line))
        ),
    ]


def check_contributing(docs: Docs) -> list[DocFinding]:
    """Check that CONTRIBUTING.md has a Guidelines section, and the template's order."""
    text = docs.files.get(CONTRIBUTING)
    if text is None:
        return []
    found = sections(text)
    missing = (
        []
        if any(title == "Guidelines" for _, title in found)
        else [
            DocFinding(
                Path(CONTRIBUTING),
                1,
                DocRule.TEMPLATE_SECTIONS,
                "Guidelines",
                expected=" › ".join(CONTRIBUTING_SECTIONS),
            ),
        ]
    )
    return [*missing, *_order(CONTRIBUTING, found, CONTRIBUTING_SECTIONS)]


def check_entry_file(docs: Docs) -> list[DocFinding]:
    """
    Check the guidelines entry file: only the template's sections, in its order.

    Each exception states what it overrides, why, and when it retires.
    """
    path = entry_file(docs)
    if path is None:
        return []
    text = docs.files[path]
    found = sections(text)
    unknown = [
        DocFinding(
            Path(path),
            line,
            DocRule.TEMPLATE_SECTIONS,
            title,
            expected=" › ".join(ENTRY_SECTIONS),
        )
        for line, title in found
        if title not in ENTRY_SECTIONS
    ]
    return [*unknown, *_order(path, found, ENTRY_SECTIONS), *_exceptions(path, text)]


def check_testing(docs: Docs) -> list[DocFinding]:
    """
    Check the testing strategy: only the template's sections, in its order.

    The entry file links it, since the entry file gives the paths it governs.
    """
    text = docs.files.get(TESTING)
    if text is None:
        return []
    found = sections(text)
    unknown = [
        DocFinding(
            Path(TESTING),
            line,
            DocRule.TEMPLATE_SECTIONS,
            title,
            expected=" › ".join(TESTING_SECTIONS),
        )
        for line, title in found
        if title not in TESTING_SECTIONS
    ]
    entry = entry_file(docs)
    unlinked = (
        [
            DocFinding(
                Path(entry),
                1,
                DocRule.TEMPLATE_SECTIONS,
                f"a link to {TESTING}",
                expected="a row under Area conventions",
            ),
        ]
        if entry is not None and not _links_to(entry, docs.files[entry], TESTING)
        else []
    )
    return [*unknown, *_order(TESTING, found, TESTING_SECTIONS), *unlinked]


def _links_to(path: str, text: str, target: str) -> bool:
    """Tell whether *text*, the file at *path*, links to the file *target*."""
    base = posixpath.dirname(path)
    return any(
        posixpath.normpath(posixpath.join(base, unquote(link.split("#")[0]))) == target
        for _, link in link_targets(text)
        if link and not SCHEME.match(link) and not link.startswith("#")
    )


def _exceptions(path: str, text: str) -> list[DocFinding]:
    return [
        DocFinding(
            Path(path),
            heading.line,
            DocRule.EXCEPTION_SHAPE,
            heading.text,
            expected=part,
        )
        for heading, body in bodies(text)
        if heading.level == SUBSECTION and heading.parent == EXCEPTIONS
        for part in _missing_parts(body)
    ]


def _missing_parts(body: str) -> list[str]:
    """Return what an exception's *body* must say and does not."""
    return [
        part
        for part, present in (
            ("Overrides [", _OVERRIDES.search(body) is not None),
            (WHY, WHY in body),
            (" or ".join(RETIRES), any(field in body for field in RETIRES)),
        )
        if not present
    ]
