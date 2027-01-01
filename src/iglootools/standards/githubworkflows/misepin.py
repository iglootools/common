"""The mise version a workflow pins."""

import re
from collections.abc import Iterable

MISE_VERSION_MARKER = "# renovate: datasource=github-releases depName=jdx/mise"


_MISE_VERSION = re.compile(
    rf"^[ \t]*{re.escape(MISE_VERSION_MARKER)}\n[ \t]*version:[ \t]*(?P<version>\S+)",
    re.MULTILINE,
)


def mise_version(current: str | None, others: Iterable[str]) -> str | None:
    """
    Return the mise version a generated workflow pins.

    The one *current*, the file as it stands, pins, since Renovate moves it there;
    else the newest one in the project's *others* workflows; None when none pins one.
    """
    if current is not None and (found := _MISE_VERSION.search(current)):
        return str(found["version"])
    versions = [
        found["version"] for text in others for found in _MISE_VERSION.finditer(text)
    ]
    return max(versions, key=mise_version_key, default=None)


def mise_version_key(version: str) -> tuple[int, ...]:
    """Return a mise *version*, of any number of parts, as a key in release order."""
    return tuple(int(part) for part in re.findall(r"\d+", version))
