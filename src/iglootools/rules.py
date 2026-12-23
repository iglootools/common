"""
The sections of iglootools/common's documents that settings and commands serve.

A rule is named by its document and heading, not by an identifier of its own: the
heading's anchor is the link, and `docs lint` fails a generated table whose link no
longer finds its heading, so a renamed heading is caught where it is cited.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class Rule:
    """A section of a document in iglootools/common: its path from the root, heading."""

    document: PurePosixPath
    heading: str
