"""Open pull requests."""

from enum import StrEnum, auto

from iglootools.github.client import GitHub, Repository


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
