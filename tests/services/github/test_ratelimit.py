from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import pytest

from iglootools.foundation.parallel import CancelledError
from iglootools.services.github.client import GitHub, RateLimitedError
from iglootools.services.github.output import format_rate_limit_wait
from iglootools.services.github.ratelimit import RateLimitPause, RateLimitWait

START = datetime(2027, 1, 1, 14, 38, tzinfo=UTC)
RESET = START + timedelta(minutes=24)


class FakeTime:
    """A clock that only sleeping moves."""

    def __init__(self) -> None:
        self.time = START

    def now(self) -> datetime:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.time += timedelta(seconds=seconds)


class FakeGitHub:
    """Turns requests away until each of *resets* in turn, and notes when each came."""

    def __init__(self, clock: FakeTime, *resets: datetime) -> None:
        self.clock = clock
        self.resets = list(resets)
        self.asked_at: list[datetime] = []

    def __call__(
        self,
        _method: str,
        _url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        self.asked_at.append(self.clock.now())
        if self.resets and self.clock.now() < self.resets[0]:
            raise RateLimitedError(self.resets[0], 403, "")
        return 200, b'"ok"'


def _pause(clock: FakeTime, reports: list[RateLimitWait]) -> RateLimitPause:
    return RateLimitPause(now=clock.now, sleep=clock.sleep, report=reports.append)


class TestRateLimitPause:
    def test_a_request_turned_away_is_sent_again_after_the_reset(self) -> None:
        clock, reports = FakeTime(), list[RateLimitWait]()
        fake = FakeGitHub(clock, RESET)
        github = _pause(clock, reports).client(GitHub("t", transport=fake))
        assert github.get("/x") == "ok"
        assert fake.asked_at == [START, RESET + timedelta(seconds=1)]
        assert reports == [RateLimitWait(START, RESET)]

    def test_requests_turned_away_together_are_reported_once(self) -> None:
        clock, reports = FakeTime(), list[RateLimitWait]()
        pause = _pause(clock, reports)

        def other_thread(*_request: object) -> tuple[int, bytes]:
            # While this request was under way, another was turned away.
            if clock.now() == START:
                pause.client(GitHub("t", FakeGitHub(clock, RESET))).get("/other")
                clock.time = START + timedelta(seconds=1)
                raise RateLimitedError(RESET, 403, "")
            return 200, b'"ok"'

        assert pause.client(GitHub("t", other_thread)).get("/x") == "ok"
        assert len(reports) == 1

    def test_a_later_limit_is_reported_again(self) -> None:
        clock, reports = FakeTime(), list[RateLimitWait]()
        pause = _pause(clock, reports)
        later = RESET + timedelta(hours=1)
        pause.client(GitHub("t", FakeGitHub(clock, RESET))).get("/x")
        pause.client(GitHub("t", FakeGitHub(clock, later))).get("/x")
        assert [wait.reset_at for wait in reports] == [RESET, later]

    def test_a_request_always_turned_away_fails(self) -> None:
        clock = FakeTime()

        def limited(*_request: object) -> tuple[int, bytes]:
            raise RateLimitedError(clock.now() + timedelta(minutes=5), 403, "")

        with pytest.raises(RateLimitedError):
            _pause(clock, []).client(GitHub("t", limited)).get("/x")
        assert clock.now() < START + timedelta(minutes=11)

    def test_only_the_time_paused_is_counted(self) -> None:
        clock = FakeTime()
        pause = _pause(clock, [])
        github = pause.client(GitHub("t", FakeGitHub(clock, RESET)))
        clock.sleep(60)
        assert pause.paused() == timedelta()
        github.get("/x")
        clock.sleep(60)
        assert pause.paused() == timedelta(minutes=23, seconds=1)

    def test_an_interrupted_sleep_ends_the_wait(self) -> None:
        clock = FakeTime()

        def interrupted(_seconds: float) -> None:
            raise CancelledError

        pause = RateLimitPause(
            now=clock.now,
            sleep=interrupted,
            report=lambda _wait: None,
        )
        with pytest.raises(CancelledError):
            pause.client(GitHub("t", FakeGitHub(clock, RESET))).get("/x")


def test_the_wait_says_until_when_and_for_how_long() -> None:
    line = format_rate_limit_wait(RateLimitWait(START, RESET), timezone=UTC)
    assert "15:02 (in 24 min)" in line
