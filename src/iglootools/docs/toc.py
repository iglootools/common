"""
Tables of contents in Markdown files, generated from their headings.

A file carries a `<!-- toc -->` ... `<!-- tocstop -->` block; everything between the
markers is regenerated from the file's `##` and `###` headings, with anchors that follow
GitHub's rules. Every tracked document long enough to scroll, with such a heading, needs
exactly one block, except the ones exempt() names; a shorter one may carry one.
"""

import re
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import accumulate, count, islice
from pathlib import Path, PurePosixPath

TOC_START = "<!-- toc -->"
TOC_END = "<!-- tocstop -->"
TOC_LEVELS = (2, 3)

AGENT_LOADED = frozenset({"AGENTS.md", "CLAUDE.md", "SKILL.md"})
"""Files an agent reads whole, often every session: a table of contents costs tokens."""
MIN_LINES = 80
"""About two screens: a shorter document is read at a glance, and needs no list."""
GENERATED = "<!-- AUTO-GENERATED"
"""How a whole generated file starts; its generator, not this tool, owns its content."""

HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# An underscore that opens or closes emphasis; inside a word (snake_case) it is text.
EMPHASIS_UNDERSCORE = re.compile(r"(?<!\w)_+|_+(?!\w)")
TOC_BLOCK = re.compile(
    rf"{re.escape(TOC_START)}\n.*?{re.escape(TOC_END)}",
    flags=re.DOTALL,
)


@dataclass(frozen=True)
class Heading:
    """A Markdown heading: its level (2 for `##`), its text, and its anchor."""

    level: int
    text: str
    anchor: str


def outside_fences(lines: Sequence[str]) -> list[str]:
    """Blank the lines inside fenced code blocks, keeping the others."""

    def step(fence: str | None, line: str) -> tuple[str | None, str]:
        opening = FENCE.match(line)
        marker = str(opening[1]) if opening is not None else None
        match fence, marker:
            case None, None:
                return None, line
            case None, str() as found:
                return found, ""
            case str() as open_fence, str() as found if found.startswith(open_fence):
                return None, ""
            case _:
                return fence, ""

    states = accumulate(
        lines,
        lambda state, line: step(state[0], line),
        initial=(None, ""),
    )
    return [visible for _, visible in islice(states, 1, None)]


def plain_text(markdown: str) -> str:
    """Return *markdown* with each link replaced by its text."""
    return LINK.sub(r"\1", markdown)


def slug(text: str) -> str:
    """GitHub's heading anchor: lower case, punctuation dropped, spaces to hyphens."""
    rendered = EMPHASIS_UNDERSCORE.sub("", plain_text(text))
    return re.sub(r"[^\w\- ]", "", rendered.lower()).replace(" ", "-")


def unique_anchors(slugs: Iterable[str]) -> list[str]:
    """
    Suffix repeats with -1, -2, skipping any suffixed form a heading already took.

    `Repeated`, `Repeated`, `Repeated-1` become `repeated`, `repeated-1` and
    `repeated-1-1`, as github-slugger does.
    """

    def assign(taken: dict[str, int], base: str) -> tuple[dict[str, int], str]:
        if base not in taken:
            return {**taken, base: 0}, base
        else:
            n = next(i for i in count(taken[base] + 1) if f"{base}-{i}" not in taken)
            return {**taken, base: n, f"{base}-{n}": 0}, f"{base}-{n}"

    states = accumulate(
        slugs,
        lambda state, base: assign(state[0], base),
        initial=({}, ""),
    )
    return [anchor for _, anchor in islice(states, 1, None)]


def headings(markdown: str) -> list[Heading]:
    """Every heading outside code blocks, with GitHub's -1, -2 on repeated anchors."""
    found = [
        (len(m.group(1)), m.group(2))
        for line in outside_fences(markdown.splitlines())
        if (m := HEADING.match(line))
    ]
    anchors = unique_anchors(slug(text) for _, text in found)
    return [
        Heading(level, text, anchor)
        for (level, text), anchor in zip(found, anchors, strict=True)
    ]


def render_toc(entries: Iterable[Heading]) -> str:
    """Return the whole block, markers included, listing *entries*' `##` and `###`."""
    listed = [h for h in entries if h.level in TOC_LEVELS]
    # Sections that start at ### are listed flush left, not as an orphan sublist.
    top = min((h.level for h in listed), default=min(TOC_LEVELS))
    lines = [
        f"{'  ' * (h.level - top)}- [{plain_text(h.text)}](#{h.anchor})" for h in listed
    ]
    return "\n".join([TOC_START, "**On this page**", "", *lines, TOC_END])


def with_toc(markdown: str) -> str:
    """Return *markdown* with its first block regenerated from its headings."""
    return TOC_BLOCK.sub(lambda _: render_toc(headings(markdown)), markdown, count=1)


class TocErrorKind(StrEnum):
    """Why a table of contents cannot be generated for a file."""

    NO_SECTIONS = "no-sections"


class TocError(ValueError):
    """A file the table of contents cannot be generated for."""

    def __init__(self, kind: TocErrorKind, path: Path | None = None) -> None:
        """Build the error from its kind and the file's path, when there is one."""
        super().__init__(f"{kind}: {path}")
        self.kind: TocErrorKind = kind
        self.path = path


def with_empty_block(markdown: str) -> str:
    """
    Insert an empty block before the first `##` or `###` heading.

    The block goes above any HTML comments directly on top of the heading. A comment
    there is usually the BEGIN marker of a generated section, such as depgraph's Module
    Overview; a block placed under it would sit inside the section, and the next
    regeneration would delete it.

    Raises TocError(NO_SECTIONS) when there is no such heading outside code blocks.
    """
    lines = markdown.splitlines(keepends=True)
    visible = outside_fences([line.rstrip("\n") for line in lines])
    first = next(
        (
            i
            for i, line in enumerate(visible)
            if (m := HEADING.match(line)) and len(m.group(1)) in TOC_LEVELS
        ),
        None,
    )
    if first is None:
        raise TocError(TocErrorKind.NO_SECTIONS)
    comments_above = next(
        i for i in range(first, -1, -1) if i == 0 or not _is_comment(visible[i - 1])
    )
    block = f"{TOC_START}\n{TOC_END}\n\n"
    return "".join([*lines[:comments_above], block, *lines[comments_above:]])


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith("<!--")


def add_block(path: Path) -> None:
    """Give *path* an empty block; regenerate() fills it in."""
    try:
        path.write_text(with_empty_block(_read(path)), encoding="utf-8")
    except TocError as error:
        raise TocError(error.kind, path) from None


def blocks(markdown: str) -> int:
    """How many blocks *markdown* opens, outside code blocks."""
    return sum(
        line.strip() == TOC_START for line in outside_fences(markdown.splitlines())
    )


def has_sections(markdown: str) -> bool:
    """Tell whether *markdown* has a `##` or `###` heading outside code blocks."""
    return any(h.level in TOC_LEVELS for h in headings(markdown))


def needs_toc(
    relative: str,
    markdown: str,
    exclude: Sequence[str] = (),
    min_lines: int = MIN_LINES,
) -> bool:
    """
    Tell whether the file at *relative* must carry a block.

    It must when it has sections, runs to at least *min_lines* lines, and is not exempt.
    """
    return (
        len(markdown.splitlines()) >= min_lines
        and has_sections(markdown)
        and not exempt(relative, markdown, exclude)
    )


def exempt(relative: str, markdown: str, exclude: Sequence[str] = ()) -> bool:
    """
    Tell whether the file at *relative* (to the project root) may go without a block.

    It may when an agent loads it whole, when the whole file is generated, or when it
    matches an *exclude* glob.
    """
    path = PurePosixPath(relative)
    return (
        path.name in AGENT_LOADED
        or markdown.startswith(GENERATED)
        or any(path.full_match(pattern) for pattern in exclude)
    )


@dataclass(frozen=True)
class Survey:
    """The tracked Markdown files, sorted by what their tables of contents need."""

    with_toc: list[Path]
    """Files with a block, which regenerate() keeps up to date."""
    missing: list[Path]
    """Files that need_toc() and have no block."""
    duplicated: list[Path]
    """Files with more than one block; only the first is ever filled in."""


def survey(
    root: Path,
    exclude: Sequence[str] = (),
    min_lines: int = MIN_LINES,
) -> Survey:
    """Sort the Markdown files git tracks under *root* by what their blocks need."""
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\0")
    texts = {name: _read(root / name) for name in tracked if name}
    return Survey(
        with_toc=[root / n for n, text in texts.items() if TOC_START in text],
        missing=[
            root / n
            for n, text in texts.items()
            if not blocks(text) and needs_toc(n, text, exclude, min_lines)
        ],
        duplicated=[root / n for n, text in texts.items() if blocks(text) > 1],
    )


def stale(paths: Iterable[Path]) -> list[Path]:
    """Return the files among *paths* whose block is out of date."""
    return [p for p in paths if with_toc(_read(p)) != _read(p)]


def regenerate(paths: Iterable[Path]) -> list[Path]:
    """Rewrite the out-of-date blocks among *paths*; returns the files it changed."""
    changed = stale(paths)
    for path in changed:
        path.write_text(with_toc(_read(path)), encoding="utf-8")
    return changed


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")
