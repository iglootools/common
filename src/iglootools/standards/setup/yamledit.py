"""
Edit the two YAML files the setup rules read, line by line.

Neither `dependabot.yml` nor `pnpm-workspace.yaml` needs more than a line added or
replaced, so no YAML library is needed to keep their comments.
"""

import re
from collections.abc import Sequence
from itertools import pairwise
from textwrap import dedent, indent

UV_ENTRY = dedent("""\
    - package-ecosystem: "uv"
      directory: "/"
      schedule:
        interval: "weekly"
      open-pull-requests-limit: 0
    """)
"""The entry every project with a uv.lock has (dependency-automation.md)."""

_ENTRY = re.compile(r"^(?P<indent>\s*)-\s*package-ecosystem:")
_LIMIT = re.compile(r"^(?P<key>\s*open-pull-requests-limit:)\s*\d+")


def set_top_level(text: str, key: str, value: str) -> str:
    """Return *text* with the document's *key* set to *value*, added at its end."""
    line = re.compile(
        rf"^{re.escape(key)}:[ \t]*[^#\n]*?(?=[ \t]*(?:#.*)?$)",
        re.MULTILINE,
    )
    if line.search(text):
        return line.sub(f"{key}: {value}", text, count=1)
    return "\n".join([*([text] if text else []), f"{key}: {value}\n"])


def add_uv_updates(dependabot: str) -> str | None:
    """Return *dependabot* updating uv too, first; None without an `updates:` list."""
    lines = dependabot.splitlines(keepends=True)
    start = next((n for n, li in enumerate(lines) if li.rstrip() == "updates:"), None)
    if start is None:
        return None
    margin = next((m["indent"] for li in lines if (m := _ENTRY.match(li))), "  ")
    return "".join(
        [*lines[: start + 1], indent(UV_ENTRY, margin), "\n", *lines[start + 1 :]],
    )


def disable_version_updates(dependabot: str) -> str:
    """Return *dependabot* with `open-pull-requests-limit: 0` in every entry."""
    lines = dependabot.splitlines(keepends=True)
    starts = [number for number, line in enumerate(lines) if _ENTRY.match(line)]
    if not starts:
        return dependabot
    entries = [lines[start:end] for start, end in pairwise([*starts, len(lines)])]
    return "".join(
        [*lines[: starts[0]], *(line for entry in entries for line in _limited(entry))],
    )


def _limited(entry: Sequence[str]) -> list[str]:
    """Return the lines of *entry* with its limit at 0, added under its last key."""
    if any(_LIMIT.match(line) for line in entry):
        return [_LIMIT.sub(r"\g<key> 0", line) for line in entry]
    opening = _ENTRY.match(entry[0])
    margin = f"{opening['indent']}  " if opening else "  "
    last = max(
        number
        for number, line in enumerate(entry)
        if number == 0 or (line.startswith(f"{margin}") and line.strip()[:1] != "#")
    )
    ended = entry[last] if entry[last].endswith("\n") else f"{entry[last]}\n"
    return [
        *entry[:last],
        ended,
        f"{margin}open-pull-requests-limit: 0\n",
        *entry[last + 1 :],
    ]
