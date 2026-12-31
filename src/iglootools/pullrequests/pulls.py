"""Open pull requests."""

from dataclasses import dataclass
from enum import StrEnum, auto

from iglootools.foundation.versions import CommitSha
from iglootools.services.github.client import GitHub, Json, Repository


def open_pull(
    github: GitHub,
    repository: Repository,
    *,
    head: str,
    base: str,
    title: str,
    body: str,
) -> int:
    """Open a pull request from *head* into *base*, and return its number."""
    created = github.request(
        "POST",
        f"/repos/{repository.slug}/pulls",
        {"head": head, "base": base, "title": title, "body": body},
    )
    return int(created["number"])


def default_branch(github: GitHub, repository: Repository) -> str:
    """Return the name of *repository*'s default branch on GitHub."""
    return str(github.get(f"/repos/{repository.slug}")["default_branch"])


class PullState(StrEnum):
    """The state of a branch's latest pull request, NONE when it has none."""

    NONE = auto()
    OPEN = auto()
    MERGED = auto()
    CLOSED = auto()


def latest_pull(
    github: GitHub,
    repository: Repository,
    branch: str,
) -> tuple[PullState, int | None]:
    """Return the state of the most recent pull request whose head is *branch*."""
    pulls = github.get(
        f"/repos/{repository.slug}/pulls?state=all&head={repository.owner}:{branch}"
        "&sort=created&direction=desc&per_page=1",
    )
    if not pulls:
        return PullState.NONE, None
    latest = pulls[0]
    if latest.get("merged_at"):
        return PullState.MERGED, int(latest["number"])
    state = PullState.OPEN if latest["state"] == "open" else PullState.CLOSED
    return state, int(latest["number"])


@dataclass(frozen=True)
class PullRequest:
    """The parts of a pull request the merge decision reads."""

    number: int
    state: str
    merged: bool
    draft: bool
    mergeable_state: str
    head_sha: CommitSha
    head_ref: str
    head_repository: str
    base_ref: str
    base_repository: str

    @property
    def from_same_repository(self) -> bool:
        """Tell whether the head branch lives in the base repository, not a fork."""
        return self.head_repository == self.base_repository


def _full_name(repo: Json) -> str:
    """Return the `owner/name` of a pull's head repository; empty once it is deleted."""
    return str(repo["full_name"]) if repo else ""


def parse_pull(data: Json) -> PullRequest:
    """Parse GitHub's JSON for a pull request."""
    head, base = data["head"], data["base"]
    return PullRequest(
        number=data["number"],
        state=data["state"],
        merged=bool(data.get("merged")),
        draft=bool(data.get("draft")),
        mergeable_state=data.get("mergeable_state") or "",
        head_sha=CommitSha(head["sha"]),
        head_ref=head["ref"],
        head_repository=_full_name(head.get("repo")),
        base_ref=base["ref"],
        base_repository=base["repo"]["full_name"],
    )


def fetch_pull(github: GitHub, repository: Repository, number: int) -> PullRequest:
    """Fetch pull request *number* from GitHub."""
    return parse_pull(github.get(f"/repos/{repository.slug}/pulls/{number}"))
