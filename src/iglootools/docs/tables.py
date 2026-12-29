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
