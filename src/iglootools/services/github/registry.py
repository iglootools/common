"""
Ask GitHub's container registry, ghcr.io, whether anyone can pull an image.

The REST API tells an image's visibility only to a token with `read:packages`, which
`gh` does not ask for by default. The registry tells it to anyone: it gives an anonymous
caller a token to pull a public image, and refuses one for a private image.
"""

from http import HTTPStatus
from urllib.parse import quote

from iglootools.services.github.client import (
    GitHubError,
    GitHubErrorKind,
    Transport,
    urllib_transport,
)

REGISTRY = "https://ghcr.io"


def is_public_image(
    owner: str,
    image: str,
    *,
    transport: Transport = urllib_transport,
) -> bool:
    """
    Tell whether anyone can pull `ghcr.io/<owner>/<image>` without logging in.

    False for a private image and for one that does not exist, which the registry does
    not tell apart. Raises GitHubError when it cannot be asked, or answers neither.
    """
    # Repository names are lower case in the registry, whatever GitHub's spelling.
    repository = quote(f"{owner}/{image}".lower())
    url = f"{REGISTRY}/token?scope=repository:{repository}:pull"
    # No Authorization: with one, the registry answers for that account.
    status, _ = transport("GET", url, {"User-Agent": "iglootools"}, None)
    match status:
        case HTTPStatus.OK:
            return True
        case HTTPStatus.UNAUTHORIZED | HTTPStatus.FORBIDDEN | HTTPStatus.NOT_FOUND:
            return False
        case _:
            raise GitHubError(
                GitHubErrorKind.REQUEST_FAILED,
                f"GET {url}: {status}",
                status,
            )
