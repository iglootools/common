"""
The organization's open dependency update pull requests, and merging the green ones.

They are Renovate's routine updates and Dependabot's security updates, the two halves
guidelines/project-setup/dependency-automation.md splits the work into: a security
update waiting unseen beside the routine ones defeats its being opened at once.

What a pull request needs next is merge-when-green's own verdict, read once without
waiting; merging goes through merge-when-green itself, so both agree with `iglootools
repo pull-requests merge-when-green` on every rule: required checks, merge commits, the
branch deleted after.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from iglootools.pullrequests import merge, verdict as pullrequests_verdict, watch
from iglootools.pullrequests.dependencies.updates import Update, parse_updates
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.services.github.repositories import OrganizationRepository

RENOVATE = "renovate[bot]"
"""The login Renovate's pull requests are opened by."""

DEPENDABOT = "dependabot[bot]"
"""The login Dependabot's pull requests are opened by."""

DEPENDENCY_BOTS = frozenset({RENOVATE, DEPENDABOT})
"""The logins of the pull requests `find_pulls` lists."""


@dataclass(frozen=True)
class RenovatePull:
    """
    An open Renovate or Dependabot pull request, and what merge-when-green does next.

    *updates* are the dependencies its body says it updates, none when the body is
    in neither bot's form. *verdict* is None when it could not be assessed, and
    *error* then says why.
    """

    repository: OrganizationRepository
    number: int
    title: str
    updates: tuple[Update, ...] = ()
    verdict: pullrequests_verdict.Verdict | None = None
    error: GitHubError | None = None

    @property
    def mergeable(self) -> bool:
        """Tell whether merge-when-green would merge it, now or once checks pass."""
        return self.verdict is not None and self.verdict.action in (
            pullrequests_verdict.Action.MERGE,
            pullrequests_verdict.Action.WAIT,
        )


@dataclass(frozen=True)
class Unread:
    """A repository or pull request, by *name*, that GitHub did not let us read."""

    name: str
    error: GitHubError


def find_pulls(
    github: GitHub,
    repository: OrganizationRepository,
) -> list[RenovatePull]:
    """
    List *repository*'s open Renovate and Dependabot pull requests, with verdicts.

    Raises GitHubError when the pull requests cannot be listed; one that cannot be
    assessed carries its problem instead.
    """
    pulls = github.get_all(f"/repos/{repository.repository.slug}/pulls?state=open")
    return [
        _assessed(
            github,
            repository,
            pull["number"],
            pull["title"],
            parse_updates(pull["body"] or ""),
        )
        for pull in pulls
        if pull["user"]["login"] in DEPENDENCY_BOTS
    ]


def _assessed(
    github: GitHub,
    repository: OrganizationRepository,
    number: int,
    title: str,
    updates: tuple[Update, ...],
) -> RenovatePull:
    try:
        verdict = merge.preview(github, repository.repository, number).verdict
    except GitHubError as error:
        return RenovatePull(repository, number, title, updates, error=error)
    return RenovatePull(repository, number, title, updates, verdict)


def merge_all(
    github: GitHub,
    pulls: Sequence[RenovatePull],
    *,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    report: Callable[[RenovatePull], watch.Report],
) -> list[tuple[RenovatePull, merge.Outcome | GitHubError]]:
    """
    Merge each of *pulls* once its checks pass, one after the other.

    Pass the pull requests of one repository: merging one can leave the next behind
    its base. Returns each one's outcome, or the error that stopped merge-when-green.
    """
    return [(pull, _merge(github, pull, sleep, now, report(pull))) for pull in pulls]


def _merge(
    github: GitHub,
    pull: RenovatePull,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    report: watch.Report,
) -> merge.Outcome | GitHubError:
    try:
        return merge.merge_when_green(
            github,
            pull.repository.repository,
            pull.number,
            sleep=sleep,
            now=now,
            report=report,
        )
    except GitHubError as error:
        return error
