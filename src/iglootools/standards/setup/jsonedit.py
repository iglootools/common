"""
Edit JSON with comments in place, keeping its comments and layout.

The VSCode, dprint and dev container files hold comments json cannot read back, so an
edit works on the text, at the offsets of what it changes. As in tomledit, the result
is read back and must hold what the document held plus the change, or the edit is
refused.
"""

import copy
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import cast

from iglootools.foundation import jsonc
from iglootools.standards.setup.fixes import Keys

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*.*?\*/', re.DOTALL)
_SPACE = re.compile(r"\s*")
_SCALAR = re.compile(r'"(?:[^"\\]|\\.)*"|[^\s,\]}]+')


@dataclass(frozen=True)
class _Node:
    """A value: where it starts and ends, and what it holds."""

    start: int
    end: int
    members: Mapping[str, _Node] = field(default_factory=dict[str, "_Node"])
    items: tuple[_Node, ...] = ()

    @property
    def last(self) -> _Node | None:
        """The last thing it holds, None when empty."""
        return next(reversed([*self.members.values(), *self.items]), None)


def set_value(text: str, keys: Keys, value: object) -> str | None:
    """Return *text* with *keys* set to *value*, None when it cannot be done safely."""

    def change(document: dict[str, object]) -> None:
        parent = _object_at(document, keys[:-1])
        parent[keys[-1]] = value

    def edit(root: _Node) -> str:
        found, missing = _walk(root, keys)
        if not missing:
            return text[: found.start] + _render(value) + text[found.end :]
        nested = value
        for key in reversed(missing[1:]):
            nested = {key: nested}
        return _append(text, found, f"{json.dumps(missing[0])}: {_render(nested)}")

    return _verified(text, change, edit)


def add_item(text: str, keys: Keys, item: str) -> str | None:
    """Return *text* with *item* ending the list at *keys*, None as set_value()."""

    def change(document: dict[str, object]) -> None:
        _list_at(document, keys).append(item)

    def edit(root: _Node) -> str:
        found, missing = _walk(root, keys)
        if missing:
            return set_value(text, keys, [item]) or text
        return _append(text, found, json.dumps(item))

    return _verified(text, change, edit)


def replace_item(text: str, keys: Keys, item: str, by: str) -> str | None:
    """Return *text* with *by* in *item*'s place in the list at *keys*, or None."""

    def change(document: dict[str, object]) -> None:
        found = _list_at(document, keys)
        found[found.index(item)] = by

    def edit(root: _Node) -> str:
        node = _item(text, root, keys, item)
        return text[: node.start] + json.dumps(by) + text[node.end :]

    return _verified(text, change, edit)


def remove_item(text: str, keys: Keys, item: str) -> str | None:
    """Return *text* without *item* in the list at *keys*, None as set_value()."""

    def change(document: dict[str, object]) -> None:
        _list_at(document, keys).remove(item)

    def edit(root: _Node) -> str:
        node = _item(text, root, keys, item)
        after = _after_comma(text, node.end)
        line = text.rfind("\n", 0, node.start) + 1
        ending = text.find("\n", after)
        alone = not text[line : node.start].strip() and not text[after:ending].strip()
        return (
            text[:line] + text[ending + 1 :]
            if alone and ending >= 0
            else text[: node.start] + text[after:].lstrip(" ")
        )

    return _verified(text, change, edit)


def _verified(
    text: str,
    change: Callable[[dict[str, object]], None],
    edit: Callable[[_Node], str],
) -> str | None:
    """Return what *edit* makes of *text*, when it reads as *change* leaves its data."""
    try:
        data = jsonc.loads(text)
        if not isinstance(data, dict):
            return None
        expected = copy.deepcopy(cast("dict[str, object]", data))
        change(expected)
        edited = edit(_parse(_without_comments(text), 0))
        return edited if jsonc.loads(edited) == expected else None
    except ValueError, TypeError, KeyError:
        return None


def _object_at(document: dict[str, object], keys: Keys) -> dict[str, object]:
    """Return the object at *keys*, made where missing; TypeError for another value."""
    current = document
    for key in keys:
        below = current.setdefault(key, {})
        if not isinstance(below, dict):
            raise TypeError(key)
        current = cast("dict[str, object]", below)
    return current


def _list_at(document: dict[str, object], keys: Keys) -> list[object]:
    """Return the list at *keys*, made where missing; TypeError for another value."""
    found = _object_at(document, keys[:-1]).setdefault(keys[-1], [])
    if not isinstance(found, list):
        raise TypeError(keys[-1])
    return cast("list[object]", found)


def _without_comments(text: str) -> str:
    """Return *text* with its comments blanked, every offset kept."""
    return _TOKEN.sub(
        lambda token: (
            re.sub(r"[^\n]", " ", token[0]) if token[0].startswith("/") else token[0]
        ),
        text,
    )


def _parse(text: str, at: int) -> _Node:
    """Read the value of *text*, comments blanked, from *at*."""
    start = _skip(text, at)
    match text[start : start + 1]:
        case "{":
            return _parse_object(text, start)
        case "[":
            return _parse_list(text, start)
        case _:
            scalar = _SCALAR.match(text, start)
            if scalar is None:
                raise ValueError(start)
            return _Node(start, scalar.end())


def _parse_object(text: str, start: int) -> _Node:
    members: dict[str, _Node] = {}
    at = _skip(text, start + 1)
    while text[at] != "}":
        key = _parse(text, at)
        value = _parse(text, _skip(text, key.end) + 1)
        members[json.loads(text[key.start : key.end])] = value
        at = _skip(text, _after_comma(text, value.end))
    return _Node(start, at + 1, members=members)


def _parse_list(text: str, start: int) -> _Node:
    items: list[_Node] = []
    at = _skip(text, start + 1)
    while text[at] != "]":
        items.append(_parse(text, at))
        at = _skip(text, _after_comma(text, items[-1].end))
    return _Node(start, at + 1, items=tuple(items))


def _skip(text: str, at: int) -> int:
    """Return the offset of the first character from *at* that is not a space."""
    found = _SPACE.match(text, at)
    return found.end() if found is not None else at


def _after_comma(text: str, at: int) -> int:
    """Return the offset after the comma following *at*, or *at* without one."""
    comma = _skip(text, at)
    return comma + 1 if text[comma : comma + 1] == "," else at


def _walk(root: _Node, keys: Keys) -> tuple[_Node, Keys]:
    """Return the deepest value on the way down *keys*, and the keys left."""
    current = root
    for depth, key in enumerate(keys):
        below = current.members.get(key)
        if below is None:
            return current, keys[depth:]
        current = below
    return current, ()


def _item(text: str, root: _Node, keys: Keys, item: str) -> _Node:
    """Return where *item* is in the list at *keys*; ValueError when it is not."""
    found, _ = _walk(root, keys)
    texts = [json.loads(text[node.start : node.end]) for node in found.items]
    return found.items[texts.index(item)]


def _append(text: str, container: _Node, rendered: str) -> str:
    """
    Return *text* with *rendered* as the last thing *container* holds.

    On a line of its own when the container closes on one, under any comment that ends
    the last line, and with a trailing comma where there was one.
    """
    last = container.last
    if last is None:
        opened = container.start + 1
        padding = " " if text[container.start] == "{" else ""
        return f"{text[:opened]}{padding}{rendered}{padding}{text[opened:].lstrip(' ')}"
    blanked = _without_comments(text)
    after = _after_comma(blanked, last.end)
    trailing = "," if after != last.end else ""
    if "\n" not in text[last.end : container.end]:
        return f"{text[: last.end]}, {rendered}{text[last.end :]}"
    ending = text.index("\n", after)
    line = text[text.rfind("\n", 0, _opening(blanked, container, last)) + 1 :]
    indent = line[: len(line) - len(line.lstrip())]
    return (
        f"{text[: last.end]},{text[after:ending]}"
        f"\n{indent}{rendered}{trailing}{text[ending:]}"
    )


def _opening(text: str, container: _Node, last: _Node) -> int:
    """Return where the line of *last*, or of its key in an object, starts it."""
    if text[container.start] == "[":
        return last.start
    return text.rfind('"', 0, text.rfind(":", 0, last.start))


def _render(value: object) -> str:
    """Return *value* as JSON on one line, spaced as dprint formats it."""
    match value:
        case dict():
            entries = cast("dict[str, object]", value).items()
            inside = ", ".join(f"{json.dumps(k)}: {_render(v)}" for k, v in entries)
            return f"{{ {inside} }}"
        case list():
            return f"[{', '.join(_render(v) for v in cast('Sequence[object]', value))}]"
        case _:
            return json.dumps(value, ensure_ascii=False)
