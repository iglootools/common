from pathlib import Path

from typer.testing import CliRunner

from iglootools.cli import app

PYPROJECT = """\
[project]
name = "x"

[tool.iglootools.commands.demo.preflight]
run = "demo/preflight.sh"
description = "Check that what the demo calls is installed"
"""


def test_nothing_is_recorded_when_the_project_s_own_check_fails(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo/demo.sh").touch()
    check = tmp_path / "demo/preflight.sh"
    check.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    check.chmod(0o755)
    result = CliRunner().invoke(
        app,
        ["--root", str(tmp_path), "repo", "demo", "record"],
    )
    assert result.exit_code == 1
    assert "demo/preflight.sh failed" in result.output
    assert "Recording" not in result.output
