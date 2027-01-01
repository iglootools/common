import json
import os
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


def _program(directory: Path, name: str, script: str) -> dict[str, str]:
    """Put a shell script called *name* first on PATH; return that environment."""
    directory.mkdir(exist_ok=True)
    program = directory / name
    program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    program.chmod(0o755)
    return {"PATH": os.pathsep.join([str(directory), os.environ["PATH"]])}


def test_a_failed_recording_exits_1_whatever_the_demo_s_status(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo/demo.sh").touch()
    result = CliRunner().invoke(
        app,
        ["--root", str(tmp_path), "repo", "demo", "record"],
        env=_program(tmp_path / "bin", "asciinema", "exit 7"),
    )
    assert result.exit_code == 1
    assert "status 7" in result.output


def test_a_dry_run_downloads_the_cast_and_uploads_nothing(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')
    run = {
        "databaseId": 1,
        "createdAt": "2026-12-01",
        "headBranch": "main",
        "displayTitle": "demo",
    }
    gh = f"""\
case "$2" in
  list) echo '{json.dumps([run])}' ;;
  download) for last; do :; done; echo '{{}}' > "$last/demo.cast" ;;
esac"""
    env = _program(tmp_path / "bin", "gh", gh)
    _program(tmp_path / "bin", "asciinema", "exit 7")
    result = CliRunner().invoke(
        app,
        ["--root", str(tmp_path), "repo", "demo", "upload", "-n", "--no-commit"],
        env=env,
    )
    assert result.exit_code == 0, result.output
    assert "[dry-run] Would upload demo.cast" in result.output
