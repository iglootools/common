from typer.testing import CliRunner

from iglootools.cli import app


def test_tab_completes_the_commands() -> None:
    """Without Typer's completion, zsh offers the names of files instead."""
    result = CliRunner().invoke(
        app,
        prog_name="iglootools",
        env={
            "_IGLOOTOOLS_COMPLETE": "complete_zsh",
            "_TYPER_COMPLETE_ARGS": "iglootools repo ch",
        },
    )

    assert '"checks"' in result.output
    assert '"checkouts"' in result.output
    assert '"docs"' not in result.output
