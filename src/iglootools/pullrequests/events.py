"""
What a long-running command is doing, reported as it happens.

Commands report events rather than lines of text, so the same progress can be printed as
lines by a single command and drawn as a live table when several run in parallel. An
event holds values: the CLI words it. The steps several commands share are here; a
command's own are beside it, such as merge.Waiting.
"""

from dataclasses import dataclass

from iglootools.services.github.client import Repository


@dataclass(frozen=True)
class Branched:
    """The work moved onto *branch*."""

    branch: str


@dataclass(frozen=True)
class Pushed:
    """*branch* was pushed to GitHub."""

    branch: str


@dataclass(frozen=True)
class Opened:
    """*repository*'s pull request *pull* was opened, or *resumed*."""

    repository: Repository
    pull: int
    resumed: bool = False
