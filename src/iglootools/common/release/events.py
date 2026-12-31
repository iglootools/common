"""What a release reports as it happens."""

from collections.abc import Callable
from dataclasses import dataclass

from iglootools.pullrequests import watch
from iglootools.pullrequests.events import Opened, Pushed


@dataclass(frozen=True)
class Tagged:
    """A progress event: the release was tagged *plugin_tag* and *plain_tag*."""

    plugin_tag: str
    plain_tag: str


type ReleaseEvent = Pushed | Opened | Tagged | watch.Waiting
"""A step of a release, as it happens."""


type Report = Callable[[ReleaseEvent], None]
"""Receives each event of a release as it happens."""
