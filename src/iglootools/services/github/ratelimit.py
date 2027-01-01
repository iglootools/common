"""
Wait out GitHub's rate limit, rather than fail on it.

A rate-limited request was turned away before GitHub acted on it, so any request can be
sent again, a merge included. The limit is the token's, so it stops every thread at
once: they share one pause, which is reported once, and none of them sends a request
during it, as GitHub may block a client that keeps asking.
"""

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import partial

from iglootools.services.github.client import GitHub, RateLimitedError, Transport

_MAX_REFUSALS = 3
"""How many times one request is turned away before its error stands."""

_MARGIN = timedelta(seconds=1)
"""Waited past the reset, which GitHub gives in whole seconds."""

_SAME_LIMIT = timedelta(minutes=1)
"""How much later a reset can be and still be the limit already reported."""

_LONGEST_SLEEP = timedelta(minutes=1)
"""A sleep stops counting while the computer is suspended, so the clock is reread."""


@dataclass(frozen=True)
class RateLimitWait:
    """A progress event: from *started_at*, every request waits until *reset_at*."""

    started_at: datetime
    reset_at: datetime


class RateLimitPause:
    """The pause the clients of one run share while GitHub's rate limit is used up."""

    def __init__(
        self,
        *,
        now: Callable[[], datetime],
        sleep: Callable[[float], None],
        report: Callable[[RateLimitWait], None],
    ) -> None:
        """Build a pause that has not started; *sleep* may raise to end the wait."""
        self._now = now
        self._sleep = sleep
        self._report = report
        self._lock = threading.Lock()
        self._since = self._until = now()
        self._ended = timedelta()

    def client(self, github: GitHub) -> GitHub:
        """
        Return *github*, with requests that wait for the rate limit to reset.

        A request still raises RateLimitedError when it is turned away 3 times.
        """
        return replace(github, transport=partial(self._send, github.transport))

    def paused(self) -> timedelta:
        """Return how long requests have been paused, the current pause included."""
        with self._lock:
            return self._ended + min(self._now(), self._until) - self._since

    def _send(
        self,
        transport: Transport,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        for _ in range(_MAX_REFUSALS - 1):
            self._wait()
            try:
                return transport(method, url, headers, body)
            except RateLimitedError as error:
                self._pause_until(error.reset_at)
        self._wait()
        return transport(method, url, headers, body)

    def _wait(self) -> None:
        while (left := self._until - self._now()) > timedelta():
            self._sleep(min(left, _LONGEST_SLEEP).total_seconds())

    def _pause_until(self, reset_at: datetime) -> None:
        """Start the pause, or extend the current one; report it unless it was."""
        with self._lock:
            now = self._now()
            until = max(reset_at, now) + _MARGIN
            ongoing = self._until > now
            reported = ongoing and until <= self._until + _SAME_LIMIT
            if ongoing:
                self._until = max(until, self._until)
            else:
                self._ended += self._until - self._since
                self._since, self._until = now, until
        if not reported:
            self._report(RateLimitWait(now, reset_at))
