"""The Markdown tables of generated documents."""

import re
from collections.abc import Iterable, Sequence

_BARE_PIPE = re.compile(r"(?<!\\)\|")


def render_table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    r"""
    Return the Markdown table of *rows* under *header*, one cell per column.

    Cells are Markdown, each on one line. GitHub ends a cell at every bare `|`, inside
    a code span too, and drops what no longer fits the columns without a word: each is
    written `\|`, which it shows as `|`. One already written so stays as it is.
    """
    return "\n".join(
        [_render_row(header), "|" + "---|" * len(header), *map(_render_row, rows)],
    )


def _render_row(cells: Sequence[str]) -> str:
    return f"| {' | '.join(_BARE_PIPE.sub(r'\\|', cell) for cell in cells)} |"


_MARKDOWN_SPECIALS = "\\*_<>[]|"


def cell(text: str) -> str:
    """
    Escape *text* for a table cell, leaving its `code spans` as they are.

    Help text is plain, so `<last release>` would read as an HTML tag and `lint-*,
    test-*` as emphasis. Splitting on backticks puts the code spans at odd indexes.
    """
    return "`".join(
        part
        if index % 2
        else "".join(f"\\{c}" if c in _MARKDOWN_SPECIALS else c for c in part)
        for index, part in enumerate(text.split("`"))
    )
