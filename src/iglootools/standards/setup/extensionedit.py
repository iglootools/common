"""Edit a dev container's list of extensions, its comments kept."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from iglootools.foundation import jsonc
from iglootools.foundation.kebab import kebab
from iglootools.standards.setup.findings import SetupRule
from iglootools.standards.setup.rules.values import mapping, strings

_VSCODE_BLOCK = re.compile(r'"vscode"\s*:\s*\{')


_EXTENSIONS_KEY = re.compile(r'"extensions"\s*:\s*\[')


_ITEM_LINE = re.compile(
    r'^(?P<indent>\s*)(?P<item>"(?:[^"\\]|\\.)*")\s*(?P<comma>,?)(?P<rest>.*)$',
)


_OPEN_AND_CLOSE = 2
"""The lines a list held one entry per line takes besides its entries: `[` and `]`."""


_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


_TOKEN = re.compile(
    r"""
    //[^\n]*                     # a line comment
    | /\*(?s:.*?)(?:\*/|\Z)      # a block comment, to the end when left open
    | "(?:[^"\\]|\\.)*"          # a string
    | "(?s:.*)                   # a string left open
    """,
    re.VERBOSE,
)
"""What a bracket or a comma may sit in without being JSON's own."""


_SILENCED = re.compile(
    rf"//\s*iglootools:\s*ignore={kebab(SetupRule.DEVCONTAINER_EXTENSIONS)}\s+\S",
)


def recommendations(extensions: str) -> list[str]:
    """Return what `.vscode/extensions.json`, as text, recommends."""
    try:
        loaded = jsonc.loads(extensions)
    except ValueError:
        return []
    return strings(mapping(loaded).get("recommendations"))


def with_extensions(devcontainer: str, recommended: Sequence[str]) -> str | None:
    """
    Return *devcontainer* installing exactly *recommended*, its comments kept.

    Edits `customizations.vscode.extensions` in place: a missing recommendation is
    added after the last entry, an extension nobody recommends is removed, unless a
    reasoned ignore comment keeps it, and each kept entry keeps its own comments.
    Returns None when the list is right already, or when the file has no such list,
    which lint-setup reports for a person to add.
    """
    span = _extensions_span(devcontainer)
    if span is None:
        return None
    start, end = span
    body = devcontainer[start:end]
    entries, trailing = _entries(body)
    if entries is None:
        return _inline(devcontainer, span, body, recommended)
    wanted = {name.lower() for name in recommended}
    kept = [
        entry for entry in entries if entry.name.lower() in wanted or entry.silenced
    ]
    have = {entry.name.lower() for entry in kept}
    indent = entries[0].indent if entries else _indent_inside(devcontainer, end)
    added = [
        _Entry(name, (), indent, "", silenced=False)
        for name in recommended
        if name.lower() not in have
    ]
    if not added and len(kept) == len(entries):
        return None
    final = [*kept, *added]
    trailing_comma = bool(entries) and bool(entries[-1].comma)
    lines = [
        line
        for index, entry in enumerate(final)
        for line in entry.render(
            comma=index < len(final) - 1 or trailing_comma,
        )
    ]
    closing = body[body.rfind("\n") + 1 :] if "\n" in body else ""
    rebuilt = "\n" + "\n".join([*lines, *trailing]) + "\n" + closing
    return devcontainer[:start] + rebuilt + devcontainer[end:]


@dataclass(frozen=True)
class _Entry:
    """One extension of the list: its name, its comments above, its own line's parts."""

    name: str
    comments: tuple[str, ...]
    indent: str
    rest: str
    silenced: bool
    comma: str = ""

    def render(self, *, comma: bool) -> list[str]:
        """Return the entry's lines, its own ending with a comma when *comma*."""
        separator = "," if comma else ""
        line = f"{self.indent}{json.dumps(self.name)}{separator}{self.rest}"
        return [*self.comments, line]


def _extensions_span(text: str) -> tuple[int, int] | None:
    """Return where the vscode extensions array's content starts and its `]` is."""
    uncommented = _blanked(text, strings=False)
    block = _VSCODE_BLOCK.search(uncommented)
    if block is None:
        return None
    key = _EXTENSIONS_KEY.search(uncommented, block.end())
    if key is None:
        return None
    bare = _blanked(text, strings=True)
    depth = 0
    for index in range(key.end() - 1, len(bare)):
        char = bare[index]
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return key.end(), index
    return None


def _blanked(text: str, *, strings: bool) -> str:
    """
    Return *text* with its comments blanked, offsets kept.

    With *strings*, the insides of strings are blanked too, so a bracket in one is not
    counted.
    """

    def blank(token: re.Match[str]) -> str:
        found = token[0]
        if found.startswith("/"):
            return re.sub(r"[^\n]", " ", found)
        return '"' + " " * (len(found) - 2) + '"' if strings else found

    return _TOKEN.sub(blank, text)


def _entries(body: str) -> tuple[list[_Entry] | None, list[str]]:
    """
    Split the array's content into entries, one per line, with the comments above each.

    Returns None for the entries when the list does not hold one entry per line, as an
    inline `["a", "b"]` does; then the comment lines after the last entry.
    """
    lines = body.split("\n")
    if len(lines) < _OPEN_AND_CLOSE or lines[0].strip() or lines[-1].strip():
        return None, []
    entries: list[_Entry] = []
    pending: list[str] = []
    for line in lines[1:-1]:
        match = _ITEM_LINE.match(line)
        if match is None:
            if _STRING.search(jsonc.strip(line)):
                return None, []
            pending.append(line)
            continue
        if _STRING.search(jsonc.strip(match["rest"])):
            return None, []
        name = json.loads(match["item"])
        comments = tuple(pending)
        entries.append(
            _Entry(
                name,
                comments,
                match["indent"],
                match["rest"],
                silenced=any(_SILENCED.search(text) for text in (*comments, line)),
                comma=match["comma"],
            ),
        )
        pending = []
    return entries, pending


def _inline(
    text: str,
    span: tuple[int, int],
    body: str,
    recommended: Sequence[str],
) -> str | None:
    """Rewrite a list not held one entry per line as an inline list."""
    try:
        current = strings(jsonc.loads("[" + body + "]"))
    except ValueError:
        return None
    if sorted(n.lower() for n in current) == sorted(n.lower() for n in recommended):
        return None
    start, end = span
    return text[:start] + ", ".join(map(json.dumps, recommended)) + text[end:]


def _indent_inside(text: str, end: int) -> str:
    """Return the indent of the line closing the list, one level deeper."""
    line = text[text.rfind("\n", 0, end) + 1 : end]
    return line[: len(line) - len(line.lstrip())] + "  "
