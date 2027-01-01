"""The releases of iglootools/common, as GitHub lists them."""

from http import HTTPStatus

from iglootools.foundation.versions import (
    CommitSha,
    InvalidVersionError,
    Version,
    parse_version,
)
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
    GitHubErrorKind,
    Repository,
)

COMMON = Repository("iglootools", "common")


def latest_release(github: GitHub) -> Version | None:
    """
    Return the newest release of common, None when it has none.

    A release is a `vX.Y.Z` tag, the one projects pin; the newest is the highest
    version, not the latest tagged. Raises GitHubError when the tags cannot be listed.
    """
    names = [str(tag["name"]) for tag in github.get_all(f"/repos/{COMMON.slug}/tags")]
    versions = [
        version for name in names if (version := _tagged_version(name)) is not None
    ]
    return max(versions, default=None)


def _tagged_version(tag: str) -> Version | None:
    """Return the version the release tag *tag* names; None for any other tag."""
    if not tag.startswith("v"):
        return None
    try:
        return parse_version(tag.removeprefix("v"))
    except InvalidVersionError:
        return None


def tag_commit(github: GitHub, version: Version) -> CommitSha:
    """
    Return the commit common's `v<version>` tag points at, through an annotated tag.

    Raises GitHubError, with status 404, when common has no such release.
    """
    try:
        ref = github.get(f"/repos/{COMMON.slug}/git/ref/tags/{version.tag}")["object"]
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        raise GitHubError(
            GitHubErrorKind.REQUEST_FAILED,
            f"{COMMON.slug} has no release {version.tag}",
            HTTPStatus.NOT_FOUND,
        ) from None
    if ref["type"] == "tag":
        ref = github.get(f"/repos/{COMMON.slug}/git/tags/{ref['sha']}")["object"]
    return CommitSha(str(ref["sha"]))
