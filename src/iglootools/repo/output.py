"""Word what happens to a checkout of a repository, for the CLI modules."""

from iglootools.repo.clone import CloneFailure, CloneFailureKind


def format_clone_failure(failure: CloneFailure) -> str:
    """Return why clone failed on a repository."""
    match failure.kind:
        case CloneFailureKind.NOT_A_CHECKOUT:
            return f"{failure.path} exists but is not a git checkout"
        case CloneFailureKind.ORIGIN_NOT_ON_GITHUB:
            detail = failure.error.detail if failure.error else ""
            return f"its origin is not a GitHub repository: {detail}"
        case CloneFailureKind.OTHER_ORIGIN:
            origin = failure.origin.slug if failure.origin else ""
            expected = failure.expected.slug if failure.expected else ""
            return f"its origin is {origin}, not {expected}"
        case CloneFailureKind.FETCH_FAILED:
            return f"git fetch failed: {failure.stderr}"
        case CloneFailureKind.CLONE_FAILED:
            return f"git clone {failure.url} failed: {failure.stderr}"
