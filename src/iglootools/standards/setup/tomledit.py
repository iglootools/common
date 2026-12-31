"""
Edit a TOML document in place, keeping its comments and layout.

tomlkit changes a value or a list where it stands. A new key goes right under its
table's header instead, since tomlkit would append it after the comment that heads the
next table. Every edit is checked: the result is read back, and must hold what the
document held plus the change, or the edit is refused. A layout these functions do not
foresee is therefore left to a person, never written wrong.
"""

import copy
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import partial
from typing import cast

import tomlkit
from tomlkit import items as toml_items
from tomlkit.exceptions import TOMLKitError

from iglootools.standards.setup.fixes import Keys

type Edit = Callable[[str, Keys, object], str | None]


def set_value(text: str, keys: Keys, value: object, *, before: str = "") -> str | None:
    """
    Return *text* with *keys* set to *value*, or None when it cannot be done safely.

    A table to add goes after the last one it belongs with, above the line starting
    with *before*, when there is one: what follows is generated.
    """
    return _first_verified(
        text,
        keys,
        value,
        (_replaced, _under_header, _nested, partial(_new_table, before=before)),
    )


def add_item(text: str, keys: Keys, item: str, *, before: str = "") -> str | None:
    """
    Return *text* with *item* at the end of the list at *keys*, or None as set_value().

    The list is made, holding *item* alone, where there is none.
    """
    data = _loads(text)
    current = _get(data, keys) if data is not None else None
    match current:
        case None:
            return set_value(text, keys, [item], before=before)
        case list():
            items = [*cast("list[object]", current), item]
            return _first_verified(text, keys, items, (_appended,))
        case _:
            return None


def _first_verified(
    text: str,
    keys: Keys,
    value: object,
    edits: Sequence[Edit],
) -> str | None:
    """Return *text* as the first of *edits* to give the expected document has it."""
    data = _loads(text)
    if data is None:
        return None
    expected = _with(data, keys, value)
    if expected is None:
        return None
    return next(
        (
            edited
            for edit in edits
            if (edited := edit(text, keys, value)) is not None
            and _loads(edited) == expected
        ),
        None,
    )


def _loads(text: str) -> dict[str, object] | None:
    try:
        return cast("dict[str, object]", tomllib.loads(text))
    except tomllib.TOMLDecodeError:
        return None


def _get(data: Mapping[str, object], keys: Keys) -> object:
    current: object = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = cast("Mapping[str, object]", current).get(key)
    return current


def _with(
    data: Mapping[str, object],
    keys: Keys,
    value: object,
) -> dict[str, object] | None:
    """Return a copy of *data* with *keys* set, None where a value is in the way."""
    document = copy.deepcopy(dict(data))
    current = document
    for key in keys[:-1]:
        below = current.setdefault(key, {})
        if not isinstance(below, dict):
            return None
        current = cast("dict[str, object]", below)
    current[keys[-1]] = value
    return document


def _parent(document: tomlkit.TOMLDocument, keys: Keys) -> dict[str, object] | None:
    """Return the table of *document* holding *keys*' last key, None when missing."""
    current: object = document
    for key in keys[:-1]:
        if not isinstance(current, dict) or key not in current:
            return None
        current = cast("dict[str, object]", current)[key]
    return cast("dict[str, object]", current) if isinstance(current, dict) else None


def _edited(
    text: str,
    keys: Keys,
    change: Callable[[dict[str, object], str], None],
) -> str | None:
    """Return *text* once *change* was made to the table holding *keys*' last key."""
    try:
        document = tomlkit.parse(text)
        parent = _parent(document, keys)
        if parent is None:
            return None
        change(parent, keys[-1])
        return tomlkit.dumps(document)
    except TOMLKitError, TypeError, ValueError:
        return None


def _replaced(text: str, keys: Keys, value: object) -> str | None:
    """Give a key the document already has its new value."""
    if _get(_loads(text) or {}, keys) is None:
        return None
    return _nested(text, keys, value)


def _nested(text: str, keys: Keys, value: object) -> str | None:
    """Set the key in a table with no header of its own, dotted or inline."""

    def assign(parent: dict[str, object], key: str) -> None:
        parent[key] = _item(value)

    return _edited(text, keys, assign)


def _appended(text: str, keys: Keys, value: object) -> str | None:
    """Add the last item of *value*, the whole list, to the list the document has."""
    items = cast("list[object]", value)

    def append(parent: dict[str, object], key: str) -> None:
        cast("list[object]", parent[key]).append(items[-1])

    return _edited(text, keys, append)


def _under_header(text: str, keys: Keys, value: object) -> str | None:
    """Add the key right under the header of its table."""
    lines = text.splitlines(keepends=True)
    header = next(
        (number for number, found in _headers(lines) if found == keys[:-1]),
        None,
    )
    if header is None:
        return None
    ending = "" if lines[header].endswith("\n") else "\n"
    return "".join(
        [
            *lines[: header + 1],
            ending,
            _assignment(keys[-1], value),
            *lines[header + 1 :],
        ],
    )


def _new_table(text: str, keys: Keys, value: object, *, before: str) -> str | None:
    """Add a table holding the key, after the last table under the same first key."""
    if len(keys) == 1:
        return None
    lines = text.splitlines(keepends=True)
    generated = [
        number
        for number, line in enumerate(lines)
        if before and line.startswith(before)
    ]
    limit = generated[0] if generated else len(lines)
    headers = [(number, found) for number, found in _headers(lines) if number < limit]
    related = [
        index for index, (_, found) in enumerate(headers) if found[:1] == keys[:1]
    ]
    following = [number for number, _ in headers[related[-1] + 1 :]] if related else []
    at = _above_comments(lines, following[0]) if following else limit
    table = ".".join(map(_key, keys[:-1]))
    head = "".join(lines[:at]).rstrip("\n")
    tail = "".join(lines[at:]).lstrip("\n")
    return "\n\n".join(
        [
            *([head] if head else []),
            f"[{table}]\n{_assignment(keys[-1], value)}".rstrip("\n"),
            *([tail] if tail else []),
        ],
    ) + ("" if tail else "\n")


def _above_comments(lines: Sequence[str], number: int) -> int:
    """Return where the comment right above line *number* starts, or *number*."""
    return next(
        (at + 1 for at in range(number - 1, -1, -1) if not lines[at].startswith("#")),
        0,
    )


def _headers(lines: Sequence[str]) -> Iterator[tuple[int, Keys]]:
    """
    Yield each table header's line, from 0, and its key.

    An array of tables has the key `()`, which matches no table: a key cannot be added
    to one of its entries by name.
    """
    for number, line in enumerate(lines):
        if not line.lstrip().startswith("["):
            continue
        found = _loads(line)
        if found is not None:
            yield number, _only_keys(found)


def _only_keys(table: Mapping[str, object]) -> Keys:
    """Return the keys leading down *table*, which holds one key at each level."""
    match list(table.items()):
        case [(key, dict() as below)]:
            return (key, *_only_keys(cast("dict[str, object]", below)))
        case _:
            return ()


def _assignment(key: str, value: object) -> str:
    return f"{_key(key)} = {_item(value).as_string()}\n"


def _key(key: str) -> str:
    return tomlkit.key(key).as_string()


def _item(value: object) -> toml_items.Item:
    """Return *value* as TOML writes it, a mapping as an inline table."""
    if not isinstance(value, dict):
        return tomlkit.item(value)
    entries = cast("dict[str, object]", value).items()
    inside = ", ".join(f"{_key(key)} = {_item(v).as_string()}" for key, v in entries)
    return tomlkit.value(f"{{ {inside} }}")
