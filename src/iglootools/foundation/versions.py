"""
The types that name a release of common, and the commit it points at.

A tool's own version, such as mise's, is not one of these: it need not be X.Y.Z.
"""

import re
from dataclasses import dataclass
from typing import NewType, override

_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)", re.ASCII)

CommitSha = NewType("CommitSha", str)
"""The full hash of a commit, as git or GitHub gives it."""


class InvalidVersionError(ValueError):
    """A release was named by something other than X.Y.Z."""

    def __init__(self, text: str) -> None:
        """Build the error from the text that is not a version."""
        super().__init__(text)
        self.text = text


@dataclass(frozen=True, order=True)
class Version:
    """A release of common, X.Y.Z. Versions compare in release order."""

    major: int
    minor: int
    patch: int

    @property
    def tag(self) -> str:
        """Return the tag the projects pin the release by."""
        return f"v{self}"

    @property
    def plugin_tag(self) -> str:
        """Return the tag `claude plugin tag` makes, which the plugin installs by."""
        return f"iglootools--v{self}"

    @override
    def __str__(self) -> str:
        """Return the version as X.Y.Z."""
        return f"{self.major}.{self.minor}.{self.patch}"


def parse_version(text: str) -> Version:
    """Return the version *text* spells as X.Y.Z; raise InvalidVersionError if none."""
    match _VERSION.fullmatch(text):
        case None:
            raise InvalidVersionError(text)
        case found:
            major, minor, patch = found.groups()
            return Version(int(major), int(minor), int(patch))
