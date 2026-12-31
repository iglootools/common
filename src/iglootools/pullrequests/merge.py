"""
Merge a pull request once every check has passed, then delete its branch.

`iglootools.pullrequests.watch` waits for the verdict; this acts on it.

- The merge names the head commit it assessed, so a push that lands in between is
  refused by GitHub rather than merged unchecked.
- The branch is deleted only after GitHub reports the pull request merged, and only when
  it belongs to the same repository. Deleting it earlier closes the pull request.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum, auto

from iglootools.foundation.versions import CommitSha
from iglootools.pullrequests.checks import fetch_checks, fetch_required
from iglootools.pullrequests.pulls import PullRequest, fetch_pull
from iglootools.pullrequests.verdict import (
    Action,
    Verdict,
    assess,
)
from iglootools.pullrequests.watch import Report, wait_for_verdict
from iglootools.services.github.client import GitHub, GitHubError, Repository


class OutcomeKind(StrEnum):
    """How merge_when_green ended."""

    MERGED = auto()
    ALREADY_MERGED = auto()
    REFUSED = auto()
    NOT_REPORTED_MERGED = auto()
    TIMED_OUT = auto()


@dataclass(frozen=True)
class Outcome:
    """
    How merge_when_green ended, the pull request, and whether its branch went.

    *verdict* is the last assessment, for a refusal or a timeout: why it stopped, or
    what it was still waiting for.
    """

    kind: OutcomeKind
    pull: PullRequest
    verdict: Verdict | None = None
    branch_deleted: bool = False

    @property
    def merged(self) -> bool:
        """Tell whether the pull request is merged, by this run or an earlier one."""
        return self.kind in (OutcomeKind.MERGED, OutcomeKind.ALREADY_MERGED)


@dataclass(frozen=True)
class Preview:
    """
    What a run would do first: the pull request, its verdict, and the branch cleanup.

    *deletes_branch* says whether a run that merges would then delete the branch.
    """

    pull: PullRequest
    verdict: Verdict
    deletes_branch: bool


def preview(
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    delete_branch: bool = True,
) -> Preview:
    """
    One assessment of *number*, without waiting or acting: what a run would do first.

    Checks that have not started count as not started, so a pull request whose checks
    GitHub has not registered yet reads as "would wait", never as "would merge".
    """
    pull = fetch_pull(github, repository, number)
    required = fetch_required(github, repository, pull.base_ref)
    checks = fetch_checks(github, repository, pull.head_sha)
    return Preview(
        pull,
        assess(pull, checks, required, settled=False, block_settled=False),
        deletes_branch=delete_branch and pull.from_same_repository,
    )


def merge_when_green(
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    report: Report,
    timeout: float = 1800,
    first_interval: float = 30,
    interval: float = 60,
    settle: float = 60,
    block_grace: float = 60,
    delete_branch: bool = True,
    expected_head: CommitSha | None = None,
) -> Outcome:
    """
    Wait for *number*'s checks, merge it with a merge commit, and delete its branch.

    Waits as `wait_for_verdict` does, with the same parameters. Returns without merging
    when a check fails, GitHub refuses, or *timeout* passes.
    """
    look = wait_for_verdict(
        github,
        repository,
        number,
        checks_only=False,
        sleep=sleep,
        now=now,
        report=report,
        timeout=timeout,
        first_interval=first_interval,
        interval=interval,
        settle=settle,
        block_grace=block_grace,
        expected_head=expected_head,
    )
    match look.verdict.action:
        case Action.DONE:
            return _cleaned(
                github,
                repository,
                look.pull,
                OutcomeKind.ALREADY_MERGED,
                delete_branch=delete_branch,
            )
        case Action.REFUSE:
            return Outcome(OutcomeKind.REFUSED, look.pull, look.verdict)
        case Action.WAIT:
            return Outcome(OutcomeKind.TIMED_OUT, look.pull, look.verdict)
        case Action.MERGE:
            _merge(github, repository, look.pull)
            merged = fetch_pull(github, repository, number)
            if not merged.merged:
                return Outcome(OutcomeKind.NOT_REPORTED_MERGED, merged)
            return _cleaned(
                github,
                repository,
                merged,
                OutcomeKind.MERGED,
                delete_branch=delete_branch,
            )


def _merge(github: GitHub, repository: Repository, pull: PullRequest) -> None:
    github.request(
        "PUT",
        f"/repos/{repository.slug}/pulls/{pull.number}/merge",
        {"merge_method": "merge", "sha": pull.head_sha},
    )


def _cleaned(
    github: GitHub,
    repository: Repository,
    pull: PullRequest,
    kind: OutcomeKind,
    *,
    delete_branch: bool,
) -> Outcome:
    if not (delete_branch and pull.from_same_repository):
        return Outcome(kind, pull)
    try:
        github.request(
            "DELETE",
            f"/repos/{repository.slug}/git/refs/heads/{pull.head_ref}",
        )
    except GitHubError as error:
        # 422 or 404: already gone, for instance deleted by the repository's setting.
        if error.status not in (404, 422):
            raise
    return Outcome(kind, pull, branch_deleted=True)
