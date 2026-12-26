from collections.abc import Iterator

import typer
from rich.markup import render

from iglootools import cli


def _help_texts(command: object, path: str = "iglootools") -> Iterator[tuple[str, str]]:
    """Yield each help text of *command* and its sub-commands, with where it is."""
    yield path, str(getattr(command, "help", None) or "")
    for parameter in getattr(command, "params", ()):
        yield f"{path} {parameter.name}", str(getattr(parameter, "help", None) or "")
    for name, sub_command in getattr(command, "commands", {}).items():
        yield from _help_texts(sub_command, f"{path} {name}")


def test_no_help_text_has_brackets_that_help_would_drop() -> None:
    """Typer reads `[tool.x]` in a help text as Rich markup, and prints nothing."""
    texts = dict(_help_texts(typer.main.get_command(cli.app)))

    assert len(texts) > 50
    assert [where for where, text in texts.items() if render(text).plain != text] == []
