"""
Decide what a pull request waits for, from what GitHub reports.

`assess` decides whether it may merge, and `assess_checks` reads the checks alone. Both
are pure; `iglootools.pullrequests.watch` fetches and sleeps. Each guard was earned:

- "No checks reported" means "not yet", never "nothing failed". GitHub registers check
  runs a few seconds after a push, so a loop that trusts an empty list merges too early.
  The checks a ruleset requires are waited for by name; in a repository that requires
  none, the first check is waited for during a settling period.
- "Blocked" with every check green is waited on for a grace period before it counts.
  GitHub recomputes the merge state a few seconds after the last required check passes,
  so a poll in between still reads the block the missing check caused. Only a block that
  outlasts the grace, such as a required review, is refused. The grace starts once every
  check is green, so a long run of checks does not use it up.
- The head commit the caller pushed is waited for during the settling period. GitHub
  reports a force-pushed pull request with its previous head for a few seconds, and that
  commit's failed checks would otherwise refuse the new one before its checks start.
  Once settled, GitHub's head stands: the caller's may be stale, not GitHub's.
- A conflict is refused once settled when a check has not started. GitHub runs no
  `pull_request` workflow while the branch conflicts with its base, so that check would
  be waited for until the timeout. The settling period leaves GitHub the time to
  recompute the merge state after a push that resolved the conflict.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum, auto

from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests.checks import Check
from iglootools.pullrequests.pulls import PullRequest

MERGEABLE_STATES = frozenset({"clean", "unstable", "has_hooks"})


class Action(StrEnum):
    """What merge_when_green does next: wait, merge, stop as done, or refuse."""

    WAIT = auto()
    MERGE = auto()
    DONE = auto()
    REFUSE = auto()


class VerdictKind(StrEnum):
    """Why merge_when_green takes the action it does."""

    ALREADY_MERGED = auto()
    CLOSED = auto()
    DRAFT = auto()
    STALE_HEAD = auto()
    CHECKS_FAILED = auto()
    CHECKS_NOT_STARTED = auto()
    CHECKS_PENDING = auto()
    NO_CHECKS_YET = auto()
    CHECKS_PASSED = auto()
    MERGEABILITY_UNKNOWN = auto()
    CLEARING_BLOCK = auto()
    BLOCKED = auto()
    BEHIND = auto()
    CONFLICTS = auto()
    NOT_MERGEABLE = auto()


@dataclass(frozen=True)
class Verdict:
    """
    The next action, why, and the values the reason names.

    *checks* are the checks that failed, have not started or are pending; *head* the
    pushed commit waited for; *base_ref* the branch the pull request merges into; and
    *mergeable_state* what GitHub reported, for a state no other kind covers.
    """

    action: Action
    kind: VerdictKind
    checks: tuple[str, ...] = ()
    head: str = ""
    base_ref: str = ""
    mergeable_state: str = ""


def assess(
    pull: PullRequest,
    checks: Sequence[Check],
    required: frozenset[str],
    *,
    settled: bool,
    block_settled: bool = True,
    expected_head: CommitSha | None = None,
) -> Verdict:
    """
    Decide what to do next, given the pull request and the checks on its head commit.

    *required* names the checks a ruleset requires. *settled* says whether the settling
    period has passed, after which a repository that requires no checks and reports none
    is taken to have none, and a head other than *expected_head* is taken as current.
    *block_settled* says whether a block that remains with every check green has
    outlasted its grace period; until then it is waited on.
    """
    match pull:
        case PullRequest(merged=True):
            return Verdict(Action.DONE, VerdictKind.ALREADY_MERGED)
        case PullRequest(state="closed"):
            return Verdict(Action.REFUSE, VerdictKind.CLOSED)
        case PullRequest(draft=True):
            return Verdict(Action.REFUSE, VerdictKind.DRAFT)
        case _:
            pass  # open and ready for review: the checks decide
    found = assess_checks(
        pull,
        checks,
        required,
        settled=settled,
        expected_head=expected_head,
    )
    if found.kind != VerdictKind.CHECKS_PASSED:
        return found
    match pull.mergeable_state:
        case state if state in MERGEABLE_STATES:
            return Verdict(Action.MERGE, VerdictKind.CHECKS_PASSED)
        case "unknown" | "":
            return Verdict(Action.WAIT, VerdictKind.MERGEABILITY_UNKNOWN)
        case "blocked" if not block_settled:
            return Verdict(Action.WAIT, VerdictKind.CLEARING_BLOCK)
        case "blocked":
            # Still blocked after the grace: a review or another rule GitHub will not
            # lift on its own.
            return Verdict(Action.REFUSE, VerdictKind.BLOCKED)
        case "behind":
            return Verdict(Action.REFUSE, VerdictKind.BEHIND, base_ref=pull.base_ref)
        case "dirty":
            return Verdict(Action.REFUSE, VerdictKind.CONFLICTS, base_ref=pull.base_ref)
        case other:
            return Verdict(
                Action.REFUSE,
                VerdictKind.NOT_MERGEABLE,
                mergeable_state=other,
            )


def assess_checks(
    pull: PullRequest,
    checks: Sequence[Check],
    required: frozenset[str],
    *,
    settled: bool,
    expected_head: CommitSha | None = None,
) -> Verdict:
    """
    Decide whether the checks on the pull request's head commit have passed.

    Reads nothing about whether it may merge, and is done once every check has passed.
    The parameters are those of `assess`.
    """
    names = {check.name for check in checks}
    failed = tuple(sorted({check.name for check in checks if check.failed}))
    pending = tuple(sorted({check.name for check in checks if not check.done}))
    missing = tuple(sorted(required - names))
    if expected_head is not None and pull.head_sha != expected_head and not settled:
        return Verdict(Action.WAIT, VerdictKind.STALE_HEAD, head=expected_head)
    if failed:
        return Verdict(Action.REFUSE, VerdictKind.CHECKS_FAILED, failed)
    if settled and pull.mergeable_state == "dirty" and (missing or not checks):
        return Verdict(Action.REFUSE, VerdictKind.CONFLICTS, base_ref=pull.base_ref)
    if missing:
        return Verdict(Action.WAIT, VerdictKind.CHECKS_NOT_STARTED, missing)
    if pending:
        return Verdict(Action.WAIT, VerdictKind.CHECKS_PENDING, pending)
    if not checks and not settled:
        return Verdict(Action.WAIT, VerdictKind.NO_CHECKS_YET)
    return Verdict(Action.DONE, VerdictKind.CHECKS_PASSED)
