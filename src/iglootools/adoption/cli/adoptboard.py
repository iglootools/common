"""The live table of an adoption: one row per project, as it moves."""

import threading
import time
from dataclasses import dataclass, field

from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from iglootools.adoption import (
    events as adoption_events,
    outcome as adoption_outcome,
    output as adoption_output,
)
from iglootools.cliwiring.console import Mark, marked, say, styled
from iglootools.pullrequests import events, watch


# iglootools: ignore=frozen-dataclass the board updates a row in place, under its lock
@dataclass
class _Row:
    """
    One project's line on the board: a spinner while it runs, its mark once done.

    The spinner is kept from one redraw to the next, as it animates from when it was
    first drawn.
    """

    stage: str = "starting"
    pull: int | None = None
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None
    mark: Mark | None = None
    spinner: Spinner = field(default_factory=lambda: Spinner("dots"))


class Board:
    """Each project's latest event, shared by the worker threads and the renderer."""

    def __init__(self, names: list[str], *, live: bool) -> None:
        """Start each row; without *live*, print the events."""
        self.rows = {name: _Row() for name in names}
        self.live = live
        self.lock = threading.Lock()

    def report(self, name: str, event: adoption_events.AdoptEvent) -> None:
        """Show *event* as what the project *name* is doing."""
        with self.lock:
            row = self.rows[name]
            row.stage = adoption_output.format_adopt_event(event)
            row.pull = _event_pull(event) or row.pull
        if not self.live:
            say(f"[{name}] {adoption_output.format_adopt_event(event)}")

    def finish(self, name: str, outcome: adoption_outcome.Outcome) -> None:
        """Show how the project *name* ended."""
        with self.lock:
            row = self.rows[name]
            row.stage = (
                f"{adoption_output.format_adopt_result(outcome.result)}: "
                f"{adoption_output.format_adopt_outcome(outcome)}"
            )
            row.pull = outcome.pull_number or row.pull
            row.finished = time.monotonic()
            row.mark = adopt_mark(outcome)

    def table(self) -> Table:
        """Return the board as it stands, to draw."""
        table = Table(box=None, pad_edge=False)
        for column in ("project", "stage", "PR", "elapsed"):
            table.add_column(column, no_wrap=column != "stage")
        with self.lock:
            for name, row in self.rows.items():
                seconds = int((row.finished or time.monotonic()) - row.started)
                table.add_row(
                    _board_project(name, row),
                    Text(row.stage)
                    if row.mark is None
                    else styled(row.stage, row.mark),
                    f"#{row.pull}" if row.pull is not None else "",
                    f"{seconds // 60}:{seconds % 60:02d}",
                )
        return table


def _event_pull(event: adoption_events.AdoptEvent) -> int | None:
    """Return the pull request an adopt event names, if any."""
    match event:
        case events.Opened() | watch.Waiting():
            return event.pull
        case (
            events.Branched()
            | events.Pushed()
            | adoption_events.FileChanged()
            | adoption_events.FileAdded()
            | adoption_events.FileFixed()
            | adoption_events.ConfigMoved()
            | adoption_events.Locking()
            | adoption_events.Finishing()
            | adoption_events.FinishingFailed()
            | adoption_events.FastForwarded()
        ):
            return None


def _board_project(name: str, row: _Row) -> Spinner | Text:
    """Return the project's cell: its spinner while it runs, then its mark."""
    if row.mark is None:
        row.spinner.update(text=Text(name))
        return row.spinner
    return marked(row.mark, name)


def adopt_mark(outcome: adoption_outcome.Outcome) -> Mark:
    """Return the mark of how an adopt ended: refused failed, a release reached ok."""
    match outcome.result:
        case adoption_outcome.Result.REFUSED:
            return Mark.FAILED
        case adoption_outcome.Result.OPENED:
            return Mark.WARNING
        case adoption_outcome.Result.MERGED | adoption_outcome.Result.UP_TO_DATE:
            return Mark.OK
