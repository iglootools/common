"""Do the same thing to every repository of the workspace at once."""

import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor


def _ignore(_item: object, _result: object) -> None:
    pass


def each[T, R](
    items: Sequence[T],
    work: Callable[[T], R],
    *,
    jobs: int | None = None,
    on_done: Callable[[T, R], None] = _ignore,
) -> list[R]:
    """
    Return *work* applied to each of *items*, in their order, running *jobs* at once.

    All of them by default: the work is almost all waiting on git, GitHub or a
    subprocess, so threads cost nothing. *work* reports its own failures in what it
    returns; an exception it raises propagates once every item has finished.
    *on_done* is given each item and its result as soon as it finishes, in the order
    they finish and on the worker's thread, so a caller can show progress.
    """

    def done(item: T) -> R:
        result = work(item)
        on_done(item, result)
        return result

    with ThreadPoolExecutor(max_workers=jobs or max(len(items), 1)) as pool:
        return list(pool.map(done, items))


type Sleep = Callable[[float], None]
"""Waits the given seconds, unless the run is interrupted first."""


class CancelledError(Exception):
    """The run was interrupted; raised from a sleep, so the item stops there."""


def interruptible_sleep(stop: threading.Event) -> Sleep:
    """Return a sleep that raises CancelledError once *stop* is set, even midway."""

    def sleep(seconds: float) -> None:
        if stop.wait(seconds):
            raise CancelledError

    return sleep


def each_interruptible[T, R](
    items: Sequence[T],
    work: Callable[[T, Sleep], R],
    *,
    stop: threading.Event,
) -> list[R]:
    """
    Return *work* applied to each of *items* at once, in their order, until stopped.

    *work* waits only through the sleep it is given. Setting *stop*, which Ctrl-C does,
    makes each item's next sleep raise CancelledError, which *work* turns into its
    result; the call returns once every item has.
    """
    sleep = interruptible_sleep(stop)
    with ThreadPoolExecutor(max_workers=max(len(items), 1)) as pool:
        futures = [pool.submit(work, item, sleep) for item in items]
        try:
            return [future.result() for future in futures]
        except KeyboardInterrupt:
            stop.set()
            return [future.result() for future in futures]
