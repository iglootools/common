import threading
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from iglootools.project.demo import player
from iglootools.project.demo.upload import DemoError, DemoErrorKind


@contextmanager
def _serving(status: int, body: str) -> Generator[str]:
    """Serve *body* with *status* at every address; yield a recording's."""

    def respond(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(status)
        handler.end_headers()
        handler.wfile.write(body.encode())

    # The server calls do_GET by name; a method of a class would read as never used.
    handler = type(
        "Handler",
        (BaseHTTPRequestHandler,),
        {"do_GET": respond, "log_message": lambda *_: None},
    )
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/a/abc"
        finally:
            server.shutdown()
            thread.join()


def test_the_title_is_read_from_the_cast_s_first_line() -> None:
    with _serving(200, '{"title": "nbkp v1.0.0 demo"}\n[0.1, "o", "hi"]\n') as url:
        assert player.fetch_title(url) == "nbkp v1.0.0 demo"


def test_a_deleted_recording_has_no_title() -> None:
    with _serving(404, "") as url:
        assert player.fetch_title(url) is None


def test_an_address_that_is_no_recording_has_no_title() -> None:
    assert player.fetch_title("file:///etc/hosts") is None


def test_a_server_error_is_not_taken_for_an_unpublished_demo() -> None:
    with _serving(500, "") as url, pytest.raises(DemoError) as raised:
        player.fetch_title(url)
    assert raised.value.kind == DemoErrorKind.SERVER_UNREACHABLE


def test_a_server_that_does_not_answer_is_an_error() -> None:
    with _serving(200, "") as url:
        pass
    with pytest.raises(DemoError) as raised:
        player.fetch_title(url)
    assert raised.value.kind == DemoErrorKind.SERVER_UNREACHABLE
