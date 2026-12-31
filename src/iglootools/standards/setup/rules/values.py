"""Read a value of a configuration file whose shape nothing has checked."""

from collections.abc import Mapping, Sequence
from typing import cast


def mapping(value: object) -> Mapping[str, object]:
    """Return *value* when it is a table or an object, else an empty one."""
    return cast("Mapping[str, object]", value) if isinstance(value, dict) else {}


def strings(value: object) -> list[str]:
    """Return the strings of *value* when it is a list, else none."""
    items = cast("list[object]", value) if isinstance(value, list) else []
    return [item for item in items if isinstance(item, str)]


def line_of(lines: Sequence[str], text: str) -> int:
    """Return the first line (1-based) holding *text*, or 1."""
    return next(
        (number for number, line in enumerate(lines, start=1) if text in line),
        1,
    )
