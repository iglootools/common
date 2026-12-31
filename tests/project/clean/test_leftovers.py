from pathlib import Path

import pytest

from iglootools.project.clean.leftovers import (
    Leftover,
    LeftoverKind,
    delete,
    disk_usage,
    find_leftovers,
)
from iglootools.tools.git.local import GitStepError
from tests.conftest import track


def _touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()


def _found(root: Path) -> list[tuple[LeftoverKind, str]]:
    return [
        (leftover.kind, leftover.path.relative_to(root).as_posix())
        for leftover in find_leftovers(root)
    ]


def test_artifacts_caches_and_bytecode_are_found(git_repo: Path) -> None:
    _touch(
        git_repo,
        "dist/pkg-1.0.whl",
        "build/lib/pkg.py",
        "pkg.egg-info/PKG-INFO",
        ".pytest_cache/v/x",
        "pkg/__pycache__/mod.cpython-315.pyc",
        "pkg/stray.pyc",
        "pkg/module.py",
    )
    assert _found(git_repo) == [
        (LeftoverKind.BUILD_ARTIFACT, "build"),
        (LeftoverKind.BUILD_ARTIFACT, "dist"),
        (LeftoverKind.BUILD_ARTIFACT, "pkg.egg-info"),
        (LeftoverKind.TOOL_CACHE, ".pytest_cache"),
        (LeftoverKind.BYTECODE, "pkg/__pycache__"),
        (LeftoverKind.BYTECODE, "pkg/stray.pyc"),
    ]


def test_environments_and_other_checkouts_are_left_alone(git_repo: Path) -> None:
    _touch(
        git_repo,
        ".venv/lib/__pycache__/x.pyc",
        "node_modules/gyp/__pycache__/x.pyc",
        ".git/hooks/__pycache__/x.pyc",
        "worktrees/other/.git",
        "worktrees/other/__pycache__/x.pyc",
    )
    assert _found(git_repo) == []


def test_a_directory_with_only_bytecode_is_found_as_a_whole(git_repo: Path) -> None:
    _touch(
        git_repo,
        "pkg/removed/__pycache__/a.pyc",
        "pkg/removed/inner/__pycache__/b.pyc",
        "pkg/kept/__pycache__/c.pyc",
        "pkg/kept/module.py",
    )
    assert _found(git_repo) == [
        (LeftoverKind.BYTECODE, "pkg/kept/__pycache__"),
        (LeftoverKind.EMPTIED_DIRECTORY, "pkg/removed"),
    ]


def test_an_empty_directory_is_not_a_leftover(git_repo: Path) -> None:
    (git_repo / "empty").mkdir()
    assert _found(git_repo) == []


def test_what_git_tracks_is_not_a_leftover(git_repo: Path) -> None:
    track(git_repo, "dist/index.html", "published")
    assert _found(git_repo) == []


def test_a_directory_that_is_no_repository_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(GitStepError):
        find_leftovers(tmp_path)


def test_a_link_is_deleted_and_not_what_it_points_to(git_repo: Path) -> None:
    _touch(git_repo, "output/site.html")
    (git_repo / "dist").symlink_to(git_repo / "output")
    delete(find_leftovers(git_repo))
    assert not (git_repo / "dist").is_symlink()
    assert (git_repo / "output/site.html").exists()


def test_disk_usage_counts_what_a_directory_contains(tmp_path: Path) -> None:
    (tmp_path / "big").write_bytes(b"x" * 100_000)
    assert disk_usage(tmp_path) >= 100_000
    assert disk_usage(tmp_path / "gone") == 0


def test_a_failure_does_not_stop_the_other_deletions(tmp_path: Path) -> None:
    broken, fine = (
        Leftover(LeftoverKind.TOOL_CACHE, tmp_path / name, 1) for name in ("a", "b")
    )
    error = PermissionError("no")

    def remove(path: Path) -> None:
        if path == broken.path:
            raise error

    assert [(d.leftover, d.error) for d in delete([broken, fine], remove=remove)] == [
        (broken, error),
        (fine, None),
    ]
