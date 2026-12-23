"""
The dependencies a Renovate or Dependabot pull request updates, read from its body.

Neither bot says what it updates anywhere but in the text of the pull request it
opens: Renovate in a Markdown table, Dependabot in a sentence per dependency. Both
are written for people, so a body in neither form yields no update rather than an
error, and the pull request's title still says what it is.
"""

import re
from dataclasses import dataclass
from itertools import takewhile


@dataclass(frozen=True)
class Update:
    """
    One dependency a pull request updates, from one version to another.

    *update_type* is Renovate's word for the size of the update (`patch`, `minor`,
    `major`, `replacement`, `digest` and so on), or None when the bot gives none, as
    Dependabot does not. *package* names both dependencies in a replacement.
    """

    package: str
    from_version: str
    to_version: str
    update_type: str | None = None


_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
"""A Markdown link, its text kept in the first group."""

_SOURCE_LINK = re.compile(r"\s*\(\[source\]\([^)]*\)\)")
"""The link to its source Renovate adds after a package's name."""

_ARROW = "→"
"""What Renovate writes between the versions, and between the two packages of a
replacement."""

_DEPENDABOT_BUMPS = re.compile(
    r"^Bumps (?:\[(?P<linked>[^\]]+)\]\([^)]*\)|(?P<plain>\S+))"
    r" from (?P<from>\S+) to (?P<to>\S+?)\.?(?: in \S+?\.?)?$",
)
"""The first line of a Dependabot pull request that updates one dependency."""

_DEPENDABOT_UPDATES = re.compile(
    r"^Updates `(?P<package>[^`]+)` from (?P<from>\S+) to (?P<to>\S+?)\.?$",
    re.MULTILINE,
)
"""A line of a Dependabot pull request that updates a group of dependencies."""


def parse_updates(body: str) -> tuple[Update, ...]:
    """
    Return the dependencies a Renovate or Dependabot pull request's *body* updates.

    In the order the body lists them, each once: Renovate lists a dependency once
    per file that pins it. Empty when the body is in neither bot's form.
    """
    lines = body.splitlines()
    found = _renovate_updates(lines) or _dependabot_updates(body, lines)
    return tuple(dict.fromkeys(found))


def _renovate_updates(lines: list[str]) -> list[Update]:
    """Read Renovate's table, its columns found by name: its config chooses them."""
    header_at = next(
        (
            at
            for at, line in enumerate(lines)
            if {"Package", "Change"} <= set(_cells(line))
        ),
        None,
    )
    if header_at is None:
        return []
    columns = _cells(lines[header_at])
    rows = _table_rows(lines[header_at + 2 :])
    return [
        update
        for row in rows
        if len(row) == len(columns)
        and (update := _renovate_update(dict(zip(columns, row, strict=True))))
    ]


def _table_rows(lines: list[str]) -> list[list[str]]:
    """Return the cells of each row, up to the first line that is not one."""
    return [
        _cells(line) for line in takewhile(lambda line: line.startswith("|"), lines)
    ]


def _cells(line: str) -> list[str]:
    """Return a table row's cells, as plain text; none when *line* is not a row."""
    if not line.startswith("|"):
        return []
    return [_plain(cell) for cell in line.strip().strip("|").split("|")]


def _plain(cell: str) -> str:
    """Return a cell's text without its links and code marks."""
    return _LINK.sub(r"\1", _SOURCE_LINK.sub("", cell)).replace("`", "").strip()


def _renovate_update(row: dict[str, str]) -> Update | None:
    """Return the update a table row describes, or None when its change has no arrow."""
    from_version, arrow, to_version = row["Change"].rpartition(_ARROW)
    if not arrow:
        return None
    return Update(
        row["Package"],
        from_version.strip(),
        to_version.strip(),
        row.get("Update") or None,
    )


def _dependabot_updates(body: str, lines: list[str]) -> list[Update]:
    """Read the sentences Dependabot opens its pull requests with."""
    grouped = [
        Update(match["package"], match["from"], match["to"])
        for match in _DEPENDABOT_UPDATES.finditer(body)
    ]
    single = _DEPENDABOT_BUMPS.match(lines[0].strip()) if lines else None
    return grouped or (
        [Update(single["linked"] or single["plain"], single["from"], single["to"])]
        if single
        else []
    )
