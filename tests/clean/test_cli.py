from pathlib import Path

from typer.testing import CliRunner

from iglootools.cli import app
from tests.conftest import git


def _clean(root: Path, *options: str, answer: str = "") -> tuple[int, str]:
    result = CliRunner().invoke(
        app,
        ["--root", str(root), "clean", *options],
        input=answer,
    )
    return result.exit_code, result.output


def _cache(checkout: Path) -> Path:
    path = checkout / ".ruff_cache"
    path.mkdir()
    (path / "data").write_text("x", encoding="utf-8")
    return path


def _worktree(clone: Path) -> Path:
    path = clone.parent / "worktree"
    git(clone, "worktree", "add", "-q", "--detach", str(path))
    return path


def test_a_dry_run_lists_and_deletes_nothing(clone: Path) -> None:
    cache = _cache(clone)
    status, output = _clean(clone, "--dry-run")
    assert status == 0
    assert "[dry-run]" in output
    assert ".ruff_cache" in output
    assert cache.exists()


def test_only_this_checkout_is_cleaned_without_asking(clone: Path) -> None:
    here, there = _cache(clone), _cache(_worktree(clone))
    assert _clean(clone)[0] == 0
    assert (here.exists(), there.exists()) == (False, True)


def test_everything_covers_the_worktrees_once_confirmed(clone: Path) -> None:
    here, there = _cache(clone), _cache(_worktree(clone))
    assert _clean(clone, "--everything", answer="n\n")[0] == 1
    assert (here.exists(), there.exists()) == (True, True)
    assert _clean(clone, "--everything", answer="y\n")[0] == 0
    assert (here.exists(), there.exists()) == (False, False)


def test_everything_does_not_ask_with_yes(clone: Path) -> None:
    there = _cache(_worktree(clone))
    assert _clean(clone, "--everything", "--yes")[0] == 0
    assert not there.exists()
