"""
The rules of the documentation guidelines that a project's Markdown files show broken.

Each rule reads the Markdown files git tracks and returns findings as values, worded by
the CLI: the documents every project has, the sections its always-on files keep and
their order, the shape of the decision log and of the guidelines, and the links between
documents. What a document says is for its reviewers; these check only what a machine
can decide.

A finding is silenced by an HTML comment naming the rule and the reason, at the end of
the line it is reported at or alone on the line above (iglootools.ignorecomments):

    <!-- iglootools: ignore=rule-why the section describes a kind, not a rule -->
"""

import posixpath
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from iglootools import ignorecomments
from iglootools.docs.toc import headings, outside_fences


class DocRule(StrEnum):
    """A rule of the documentation guidelines a project's Markdown breaks."""

    REQUIRED_DOC = "required-doc"
    GUIDELINES_FORM = "guidelines-form"
    TEMPLATE_SECTIONS = "template-sections"
    EXCEPTION_SHAPE = "exception-shape"
    AGENTS_MD_SIZE = "agents-md-size"
    AGENTS_MD_IMPORT = "agents-md-import"
    DOC_TRIO = "doc-trio"
    ADR_SHAPE = "adr-shape"
    ADR_APPEND_ONLY = "adr-append-only"
    RULE_WHY = "rule-why"
    RULE_CHECKED = "rule-checked"
    BROKEN_LINK = "broken-link"
    SELF_LINK = "self-link"
    PLAIN_WORDS = "plain-words"
    INVALID_IGNORE = "invalid-ignore"


@dataclass(frozen=True)
class DocFinding:
    """
    A broken rule, at a line (1-based) of a file relative to the project's root.

    *subject* is what the rule found (a document, a heading, a link), and *expected*
    what it should be, when the rule knows.
    """

    path: Path
    line: int
    rule: DocRule
    subject: str
    expected: str | None = None


AGENTS_MD = "AGENTS.md"
CONTRIBUTING = "CONTRIBUTING.md"
README = "README.md"
ADR = "docs/architecture-decision-record.md"
ENTRY_FILES = ("docs/guidelines.md", "docs/guidelines/README.md")
ALWAYS = (
    README,
    CONTRIBUTING,
    AGENTS_MD,
    "docs/setup-development-environment.md",
    "docs/building-and-testing.md",
)
"""The documents every project has (layout.md › Write the documents …)."""

RELEASING = "docs/releasing-and-publishing.md"
TESTING = "docs/guidelines/testing.md"
"""The project's testing strategy (documents/testing.md)."""
_TEST_FILE = re.compile(
    r"(?:^|/)tests?/|(?:^|/)test_[^/]*\.py$|_test\.py$|\.(?:test|spec)\.[^/.]+$",
)
"""A path git tracks that holds tests: under `tests/` or `test/`, or named as one."""
RELEASE_WORKFLOWS = (".github/workflows/release.yml", ".github/workflows/publish.yml")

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

TRIO = ("docs/domain.md", "docs/architecture.md", "docs/internals.md")
GLOSSARY = "Glossary"
SECTION = 2
"""The level of a section heading, `##`."""
SUBSECTION = 3
ADR_SECTIONS = ("Context", "Decision", "Consequences")
ADR_FIELDS = ("**Date:**", "**Status:**")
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
COMMON_PACKAGE = "iglootools"
COMMON_NOT_RULES = frozenset({"guidelines/philosophy.md"})
"""Common's guidelines files that argue principles rather than state rules."""

_OVERRIDES = re.compile(r"\bOverrides\s+\[")
_ADR_HEADING = re.compile(r"^ADR-(\d+)\s+—\s+\S")
_IMPORT = re.compile(r"(?:^|\s)@[\w.~/-]*\w")
_CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")
_INLINE_LINK = re.compile(
    r"!?\[(?:[^\]\\]|\\.)*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+\"[^\"]*\")?\s*\)",
)
_REFERENCE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_HTML_ANCHOR = re.compile(r"<a\s+(?:id|name)=\"([^\"]+)\"")


@dataclass(frozen=True)
class Docs:
    """A project's Markdown, and what the rules read about the project around it."""

    files: Mapping[str, str]
    """Every tracked Markdown file, by its path relative to the root, to its text."""
    tracked: frozenset[str]
    """Every tracked file."""
    is_common: bool = False
    repository: str | None = None
    """The project's `owner/name` on GitHub, when its origin says."""
    adr_on_default_branch: str | None = None
    """The decision log as the default branch has it, None when it has none."""


def read_docs(
    root: Path,
    tracked: Iterable[str],
    *,
    is_common: bool,
    repository: str | None,
    adr_on_default_branch: str | None,
    exclude: Sequence[str] = (),
) -> Docs:
    """
    Read the tracked Markdown under *root*, less what matches an *exclude* glob.

    An excluded file is still a link's valid target, but its own links and shape go
    unchecked: a site's pages, whose links are the site's routes.
    """
    paths = frozenset(tracked)
    return Docs(
        files={
            path: (root / path).read_text(encoding="utf-8")
            for path in sorted(paths)
            if path.endswith(".md")
            and (root / path).is_file()
            and not any(PurePosixPath(path).full_match(glob) for glob in exclude)
        },
        tracked=paths,
        is_common=is_common,
        repository=repository,
        adr_on_default_branch=adr_on_default_branch,
    )


def check_docs(docs: Docs) -> list[DocFinding]:
    """Return what *docs* breaks, less the findings its comments silence."""
    findings = [
        *check_required(docs),
        *check_guidelines_form(docs),
        *check_agents_md(docs),
        *check_contributing(docs),
        *check_entry_file(docs),
        *check_testing(docs),
        *check_trio(docs),
        *check_adr(docs),
        *check_rule_why(docs),
        *check_rule_checked(docs),
        *check_links(docs),
        *check_plain_words(docs),
    ]
    known = set(DocRule)
    ignores = {
        path: ignorecomments.find(outside_fences(text.splitlines()))
        for path, text in docs.files.items()
    }
    return [
        *(
            finding
            for finding in findings
            if not ignorecomments.silences(
                ignores.get(finding.path.as_posix(), []),
                finding.rule,
                finding.line,
                known,
            )
        ),
        *(
            DocFinding(Path(path), ignore.line, DocRule.INVALID_IGNORE, ignore.rule)
            for path, found in ignores.items()
            for ignore in ignorecomments.invalid(found, known)
        ),
    ]


# layout.md › Write the documents the project's shape calls for


def check_required(docs: Docs) -> list[DocFinding]:
    """Check that the documents every project has, and those it calls for, exist."""
    entry = [] if docs.is_common else [" or ".join(ENTRY_FILES)]
    releasing = (
        [RELEASING] if any(path in docs.tracked for path in RELEASE_WORKFLOWS) else []
    )
    testing = [] if docs.is_common or not has_tests(docs) else [TESTING]
    wanted = [*ALWAYS, *releasing, *testing]
    missing = [path for path in wanted if path not in docs.files]
    no_entry = [
        names for names in entry if not any(p in docs.files for p in ENTRY_FILES)
    ]
    return [
        DocFinding(Path(name.split(" or ")[0]), 1, DocRule.REQUIRED_DOC, name)
        for name in [*missing, *no_entry]
    ]


# layout.md › Keep the project's guidelines at conventional paths


def check_guidelines_form(docs: Docs) -> list[DocFinding]:
    """
    Check that no guidelines take both forms: a `guidelines.md` beside a `guidelines/`.

    The file is reported, and the directory's `README.md` is where it belongs.
    """
    if docs.is_common:
        return []
    return [
        DocFinding(
            Path(path),
            1,
            DocRule.GUIDELINES_FORM,
            path,
            expected=f"{directory}/{README}",
        )
        for path in sorted(docs.files)
        if PurePosixPath(path).name == "guidelines.md"
        for directory in [path.removesuffix(".md")]
        if any(other.startswith(f"{directory}/") for other in docs.tracked)
    ]


def has_tests(docs: Docs) -> bool:
    """Tell whether git tracks a test file in the project."""
    return any(_TEST_FILE.search(path) for path in docs.tracked)


# documents/agents-md.md, layout.md, documents/guidelines.md, documents/testing.md


def _sections(text: str, level: int = 2) -> list[tuple[int, str]]:
    """Return each heading of *level*, outside code, with its line (1-based)."""
    marker = "#" * level + " "
    return [
        (number, line[len(marker) :].strip())
        for number, line in enumerate(outside_fences(text.splitlines()), start=1)
        if line.startswith(marker)
    ]


def _order(
    path: str,
    found: Sequence[tuple[int, str]],
    template: Sequence[str],
) -> list[DocFinding]:
    """Report each template section found out of the template's order."""
    known = [(line, title) for line, title in found if title in template]
    findings: list[DocFinding] = []
    last = -1
    for line, title in known:
        position = template.index(title)
        if position < last:
            findings.append(
                DocFinding(
                    Path(path),
                    line,
                    DocRule.TEMPLATE_SECTIONS,
                    title,
                    expected=" › ".join(template),
                ),
            )
        last = max(last, position)
    return findings


def check_agents_md(docs: Docs) -> list[DocFinding]:
    """Check AGENTS.md's sections, its length, and that it imports nothing."""
    text = docs.files.get(AGENTS_MD)
    if text is None:
        return []
    found = _sections(text)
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
            for match in _IMPORT.finditer(_without_code_spans(line))
        ),
    ]


def check_contributing(docs: Docs) -> list[DocFinding]:
    """Check that CONTRIBUTING.md has a Guidelines section, and the template's order."""
    text = docs.files.get(CONTRIBUTING)
    if text is None:
        return []
    found = _sections(text)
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


def entry_file(docs: Docs) -> str | None:
    """Return the project's guidelines entry file, None when it has none."""
    return next((path for path in ENTRY_FILES if path in docs.files), None)


def check_entry_file(docs: Docs) -> list[DocFinding]:
    """
    Check the guidelines entry file: only the template's sections, in its order.

    Each exception states what it overrides, why, and when it retires.
    """
    path = entry_file(docs)
    if path is None:
        return []
    text = docs.files[path]
    found = _sections(text)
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
    found = _sections(text)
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
        if link and not _SCHEME.match(link) and not link.startswith("#")
    )


def _exceptions(path: str, text: str) -> list[DocFinding]:
    findings: list[DocFinding] = []
    for heading, body in _bodies(text):
        if heading.level != SUBSECTION or heading.parent != EXCEPTIONS:
            continue
        missing = [
            part
            for part, present in (
                ("Overrides [", _OVERRIDES.search(body) is not None),
                (WHY, WHY in body),
                (" or ".join(RETIRES), any(field in body for field in RETIRES)),
            )
            if not present
        ]
        findings.extend(
            DocFinding(
                Path(path),
                heading.line,
                DocRule.EXCEPTION_SHAPE,
                heading.text,
                expected=part,
            )
            for part in missing
        )
    return findings


@dataclass(frozen=True)
class _Section:
    level: int
    text: str
    line: int
    parent: str | None
    """The title of the `##` section a `###` heading sits in."""
    has_children: bool


def _bodies(text: str) -> list[tuple[_Section, str]]:
    """Return each heading of level 2 or more, with the text up to the next heading."""
    lines = outside_fences(text.splitlines())
    found = [
        (number, heading)
        for number, line in enumerate(lines)
        if (heading := _heading(line)) is not None
    ]
    sections: list[tuple[_Section, str]] = []
    parent: str | None = None
    for index, (number, (level, title)) in enumerate(found):
        if level == SECTION:
            parent = title
        following = found[index + 1] if index + 1 < len(found) else None
        end = following[0] if following is not None else len(lines)
        sections.append(
            (
                _Section(
                    level=level,
                    text=title,
                    line=number + 1,
                    parent=parent if level > SECTION else None,
                    has_children=following is not None and following[1][0] > level,
                ),
                "\n".join(lines[number + 1 : end]),
            ),
        )
    return [(section, body) for section, body in sections if section.level >= SECTION]


def _heading(line: str) -> tuple[int, str] | None:
    match = re.match(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", line)
    return (len(match[1]), str(match[2])) if match is not None else None


# documents/domain-architecture-internals.md


def check_trio(docs: Docs) -> list[DocFinding]:
    """
    Check that domain, architecture and internals link each other from the opening.

    domain.md also ends with its glossary.
    """
    present = [path for path in TRIO if path in docs.files]
    findings: list[DocFinding] = []
    for path in present:
        text = docs.files[path]
        opening = text.split("\n## ", 1)[0]
        findings.extend(
            DocFinding(
                Path(path),
                1,
                DocRule.DOC_TRIO,
                PurePosixPath(other).name,
                expected="a link in the opening",
            )
            for other in present
            if other != path and PurePosixPath(other).name not in opening
        )
    domain = docs.files.get(TRIO[0])
    if domain is not None:
        sections = _sections(domain)
        if sections and sections[-1][1] != GLOSSARY:
            findings.append(
                DocFinding(
                    Path(TRIO[0]),
                    sections[-1][0],
                    DocRule.DOC_TRIO,
                    sections[-1][1],
                    expected=f"## {GLOSSARY} last",
                ),
            )
    return findings


# documents/architecture-decision-record.md


def adr_entries(text: str) -> list[tuple[int, int | None, str, str]]:
    """
    Return each `##` entry of a decision log: its line, number, title and text.

    The number is None for a `##` heading that is not an entry.
    """
    lines = outside_fences(text.splitlines())
    raw = text.splitlines()
    starts = [number for number, line in enumerate(lines) if line.startswith("## ")]
    entries: list[tuple[int, int | None, str, str]] = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(raw)
        title = lines[start][3:].strip()
        match = _ADR_HEADING.match(title)
        entries.append(
            (
                start + 1,
                int(match[1]) if match is not None else None,
                title,
                "\n".join(raw[start:end]),
            ),
        )
    return entries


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
    findings: list[DocFinding] = []
    for expected, (line, number, title, body) in enumerate(entries, start=1):
        if number != expected:
            findings.append(
                DocFinding(
                    Path(ADR),
                    line,
                    DocRule.ADR_SHAPE,
                    title,
                    expected=f"ADR-{expected:03}",
                ),
            )
        sections = {title for _, title in _sections(body, 3)}
        findings.extend(
            DocFinding(Path(ADR), line, DocRule.ADR_SHAPE, title, expected=part)
            for part in (*ADR_FIELDS, *(f"### {s}" for s in ADR_SECTIONS))
            if (part.startswith("###") and part[4:] not in sections)
            or (not part.startswith("###") and part not in body)
        )
    return [*findings, *_rewritten(docs, entries)]


def _rewritten(
    docs: Docs,
    entries: Sequence[tuple[int, int | None, str, str]],
) -> list[DocFinding]:
    if docs.adr_on_default_branch is None:
        return []
    now = {number: (line, body) for line, number, _, body in entries}
    findings: list[DocFinding] = []
    for _, number, title, body in adr_entries(docs.adr_on_default_branch):
        if number is None:
            continue
        current = now.get(number)
        if current is None or _comparable(current[1]) != _comparable(body):
            findings.append(
                DocFinding(
                    Path(ADR),
                    current[0] if current is not None else 1,
                    DocRule.ADR_APPEND_ONLY,
                    title,
                ),
            )
    return findings


def _comparable(body: str) -> str:
    """
    Return *body* without what an entry may change: its status, and its links' targets.

    A link's target moves when the document or heading it points at does, which leaves
    the decision as it was recorded.
    """
    paragraphs = body.strip().split("\n\n")
    kept = "\n\n".join(p for p in paragraphs if ADR_FIELDS[1] not in p)
    return _INLINE_LINK.sub(_without_target, kept)


def _without_target(link: re.Match[str]) -> str:
    start, end = link.span(1)
    offset = link.start()
    return link[0][: start - offset] + link[0][end - offset :]


# documents/guidelines.md › State the rule, then why, then the details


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

    A rule is a heading with no heading under it, outside a Rationale section. In the
    entry file and the testing strategy, only the `###` headings of their Exceptions
    and Rules sections are.
    """
    entry = entry_file(docs)
    found: list[RuleSection] = []
    for path in guideline_files(docs):
        rationale: int | None = None
        for section, body in _bodies(docs.files[path]):
            if section.text == RATIONALE:
                rationale = section.level
                continue
            if rationale is not None and section.level > rationale:
                continue
            rationale = None
            ruled = section.level == SUBSECTION and section.parent in ENTRY_RULES
            if (path in {entry, TESTING} and not ruled) or section.has_children:
                continue
            found.append(
                RuleSection(path, section.text, section.line, body, section.parent),
            )
    return found


def check_rule_why(docs: Docs) -> list[DocFinding]:
    """Check that each rule in a guidelines file says why, under `**Why:**`."""
    return [
        DocFinding(Path(rule.path), rule.line, DocRule.RULE_WHY, rule.heading)
        for rule in rule_sections(docs)
        if WHY not in rule.body
    ]


# documents/guidelines.md › Say which check enforces the rule, or why none does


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
    text = _CODE_SPAN.sub("", " ".join(body.split()))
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


# layout.md › Link with relative paths; writing.md › Give each fact one home


def _without_code_spans(line: str) -> str:
    return _CODE_SPAN.sub(lambda match: " " * len(match[0]), line)


def link_targets(text: str) -> list[tuple[int, str]]:
    """Return every link target outside code, with its line (1-based)."""
    found: list[tuple[int, str]] = []
    for number, line in enumerate(outside_fences(text.splitlines()), start=1):
        visible = _without_code_spans(line)
        targets = [match[1] for match in _INLINE_LINK.finditer(visible)]
        reference = _REFERENCE.match(visible)
        if reference is not None:
            targets.append(reference[1])
        found.extend((number, target.strip("<>")) for target in targets)
    return found


def anchors(text: str) -> set[str]:
    """Return the anchors a Markdown file offers: its headings' and its HTML ones."""
    return {heading.anchor for heading in headings(text)} | {
        str(anchor) for anchor in _HTML_ANCHOR.findall(text)
    }


def check_links(docs: Docs) -> list[DocFinding]:
    """
    Check every relative link: its file is tracked, and its anchor is a heading's.

    A link to this repository by its GitHub URL is reported too, outside README.md,
    which PyPI also renders.
    """
    directories = {posixpath.dirname(path) for path in docs.tracked} | {
        parent.as_posix()
        for path in docs.tracked
        for parent in PurePosixPath(path).parents
    }
    cache: dict[str, set[str]] = {}
    findings: list[DocFinding] = []
    for path, text in docs.files.items():
        for line, target in link_targets(text):
            finding = _check_link(
                docs,
                path,
                line,
                target,
                directories=directories,
                cache=cache,
            )
            if finding is not None:
                findings.append(finding)
    return findings


def _check_link(
    docs: Docs,
    path: str,
    line: int,
    target: str,
    *,
    directories: set[str],
    cache: dict[str, set[str]],
) -> DocFinding | None:
    if _SCHEME.match(target):
        return _self_link(docs, path, line, target)
    file_part, _, fragment = target.partition("#")
    if not file_part:
        resolved = path
    else:
        base = "" if file_part.startswith("/") else posixpath.dirname(path)
        resolved = posixpath.normpath(
            posixpath.join(base, unquote(file_part).lstrip("/")),
        )
        if resolved.startswith(".."):
            return None
        if resolved not in docs.tracked and resolved.rstrip("/") not in directories:
            return DocFinding(Path(path), line, DocRule.BROKEN_LINK, target)
    if not fragment or not resolved.endswith(".md") or resolved not in docs.files:
        return None
    offered = cache.setdefault(resolved, anchors(docs.files[resolved]))
    if unquote(fragment).lower() in {anchor.lower() for anchor in offered}:
        return None
    return DocFinding(
        Path(path),
        line,
        DocRule.BROKEN_LINK,
        target,
        expected="a heading of the target",
    )


def _self_link(docs: Docs, path: str, line: int, target: str) -> DocFinding | None:
    if docs.repository is None or PurePosixPath(path).name == README:
        return None
    prefix = f"https://github.com/{docs.repository}/"
    if not target.startswith((f"{prefix}blob/", f"{prefix}tree/")):
        return None
    return DocFinding(
        Path(path),
        line,
        DocRule.SELF_LINK,
        target,
        expected="a relative path",
    )


# writing.md › Write plainly, in short sentences and common words

INFLATED_WORDS = (
    "leverage",
    "leverages",
    "leveraged",
    "leveraging",
    "utilize",
    "utilizes",
    "utilized",
    "utilizing",
    "utilise",
    "utilises",
    "utilised",
    "utilising",
    "delve",
    "delves",
    "delving",
    "seamless",
    "seamlessly",
    "robust",
    "robustly",
    "comprehensive",
    "comprehensively",
    "crucial",
    "crucially",
    "pivotal",
    "paramount",
    "streamline",
    "streamlines",
    "streamlined",
    "empower",
    "empowers",
    "holistic",
    "synergy",
    "cutting-edge",
    "tapestry",
    "myriad",
    "plethora",
    "meticulous",
    "meticulously",
    "in order to",
    "it's worth noting",
    "it is worth noting",
    "a testament to",
)
"""The words and phrases writing.md asks to replace or drop, in any form listed."""

_INFLATED = re.compile(
    r"(?<![\w-])(?:"
    + "|".join(re.escape(word).replace("'", "['\u2019]") for word in INFLATED_WORDS)
    + r")(?![\w-])",
    re.IGNORECASE,
)
_HTML_COMMENT = re.compile(r"<!--.*?-->")
_LINK_TARGET = re.compile(r"\]\([^)]*\)")


def check_plain_words(docs: Docs) -> list[DocFinding]:
    """
    Report each inflated word or phrase in the prose, outside code and comments.

    Link targets are left out too: a URL is not prose.
    """
    return [
        DocFinding(Path(path), number, DocRule.PLAIN_WORDS, match[0])
        for path, text in docs.files.items()
        for number, line in enumerate(outside_fences(text.splitlines()), start=1)
        for match in _INFLATED.finditer(_prose(line))
    ]


def _prose(line: str) -> str:
    visible = _HTML_COMMENT.sub(" ", _without_code_spans(line))
    return _LINK_TARGET.sub("]", visible)
