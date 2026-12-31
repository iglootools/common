"""Look at a pull request until its checks leave nothing to wait for."""

from collections.abc import Callable
from dataclasses import dataclass

from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests.checks import Check, fetch_checks, fetch_required
from iglootools.pullrequests.pulls import PullRequest, fetch_pull
from iglootools.pullrequests.verdict import (
    Action,
    Verdict,
    VerdictKind,
    assess,
    assess_checks,
)
from iglootools.services.github.client import GitHub, Repository


@dataclass(frozen=True)
class Waiting:
    """A progress event: merge_when_green waits on *pull*, as *verdict* says."""

    pull: int
    verdict: Verdict


type Report = Callable[[Waiting], None]
"""Receives each change in what merge_when_green waits for, as it happens."""


@dataclass(frozen=True)
class Look:
    """What one look at a pull request found: its state, its checks, the verdict."""

    pull: PullRequest
    checks: tuple[Check, ...]
    verdict: Verdict

    @property
    def failed(self) -> tuple[Check, ...]:
        """Return the checks that failed, by name."""
        failed = (check for check in self.checks if check.failed)
        return tuple(sorted(failed, key=lambda check: check.name))


def look_at_checks(github: GitHub, repository: Repository, number: int) -> Look:
    """
    Look at *number*'s checks once, without waiting: what `wait_for_verdict` sees first.

    Checks that have not started count as not started, as they do for `preview`.
    """
    pull = fetch_pull(github, repository, number)
    required = fetch_required(github, repository, pull.base_ref)
    checks = tuple(fetch_checks(github, repository, pull.head_sha))
    return Look(pull, checks, assess_checks(pull, checks, required, settled=False))


def wait_for_verdict(
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    checks_only: bool,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    report: Report,
    timeout: float = 1800,
    first_interval: float = 30,
    interval: float = 60,
    settle: float = 60,
    block_grace: float = 60,
    expected_head: CommitSha | None = None,
) -> Look:
    """
    Look at *number* until there is nothing left to wait for, and return the last look.

    Its verdict says to wait only when *timeout* passed first. *checks_only* decides
    from the checks alone (`assess_checks`), not from whether it may merge (`assess`).
    *expected_head* is the commit the caller last pushed to the branch, when it knows
    it: GitHub's head is not trusted until it matches, or the settling period passes.
    Polls *first_interval* after the first look, then every *interval*: most checks take
    a minute or more, so polling faster only spends API requests, which several runs in
    parallel share under one rate limit.
    """
    start = now()
    pull = fetch_pull(github, repository, number)
    required = fetch_required(github, repository, pull.base_ref)
    last: Verdict | None = None
    green_but_blocked_since: float | None = None
    waited = False
    while True:
        checks = tuple(fetch_checks(github, repository, pull.head_sha))
        settled = now() - start >= settle
        verdict = (
            assess_checks(
                pull,
                checks,
                required,
                settled=settled,
                expected_head=expected_head,
            )
            if checks_only
            else assess(
                pull,
                checks,
                required,
                settled=settled,
                block_settled=green_but_blocked_since is not None
                and now() - green_but_blocked_since >= block_grace,
                expected_head=expected_head,
            )
        )
        if verdict.kind != VerdictKind.CLEARING_BLOCK:
            green_but_blocked_since = None
        elif green_but_blocked_since is None:
            green_but_blocked_since = now()
        if verdict.action != Action.WAIT or now() - start >= timeout:
            return Look(pull, checks, verdict)
        if verdict != last:
            report(Waiting(number, verdict))
            last = verdict
        sleep(interval if waited else first_interval)
        waited = True
        pull = fetch_pull(github, repository, number)
