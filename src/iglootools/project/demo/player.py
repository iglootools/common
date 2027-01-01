"""The server that plays the published recordings, asciinema.org by default."""

import urllib.error
import urllib.request
from http import HTTPStatus
from http.client import HTTPException

from iglootools.project.demo.upload import (
    DemoError,
    DemoErrorKind,
    parse_title,
    recording_url,
)

_HEADER_LIMIT = 64 * 1024
"""The most bytes read of a cast: its first line holds the title, and is short."""


def fetch_title(url: str) -> str | None:
    """
    Return the title of the recording published at *url*.

    None when it has none, or nothing is published there. Raises
    DemoError(SERVER_UNREACHABLE) when the server does not say: taking that for an
    unpublished demo would publish it twice.
    """
    if recording_url(url) != url:
        return None
    request = urllib.request.Request(  # noqa: S310 - recording_url matches http and https alone
        f"{url}.cast",
        headers={"User-Agent": "iglootools"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - as above
            header = bytes(response.readline(_HEADER_LIMIT))
    except urllib.error.HTTPError as error:
        with error:
            if error.code in (HTTPStatus.NOT_FOUND, HTTPStatus.GONE):
                return None
            raise DemoError(
                DemoErrorKind.SERVER_UNREACHABLE,
                stderr=f"{url}: {error}",
            ) from error
    except (OSError, HTTPException) as error:
        raise DemoError(
            DemoErrorKind.SERVER_UNREACHABLE,
            stderr=f"{url}: {error}",
        ) from error
    return parse_title(header.decode(errors="replace"))
