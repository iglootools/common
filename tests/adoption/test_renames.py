from pathlib import Path

import pytest

from iglootools.adoption import renames
from tests.conftest import track

_RENAMED = renames.patterns(
    {
        "build": "repo project run",
        "common adopt": "repo pins adopt",
        "common adopt-all": "workspace pins adopt",
        "repo checks": "repo checks list",
    },
    {"repo checks": "list|lint"},
)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            'run = "uv run --no-sync iglootools build --fix lint"',
            'run = "uv run --no-sync iglootools repo project run --fix lint"',
        ),
        (
            "fix with `iglootools common adopt`",
            "fix with `iglootools repo pins adopt`",
        ),
        (
            "iglootools common adopt-all --latest",
            "iglootools workspace pins adopt --latest",
        ),
        ("iglootools repo checks -o json", "iglootools repo checks list -o json"),
        ("iglootools repo checks lint types", "iglootools repo checks lint types"),
        ("iglootools python build", "iglootools python build"),
        ("iglootools common adoption", "iglootools common adoption"),
    ],
)
def test_rename_replaces_whole_command_names_only(before: str, after: str) -> None:
    assert renames.rename(before, _RENAMED)[0] == after


def test_a_new_name_is_left_as_it_is() -> None:
    for _, new in _RENAMED:
        assert renames.rename(new, _RENAMED) == (new, 0)


def test_rename_counts_every_old_name() -> None:
    text = "iglootools build; iglootools common adopt; iglootools common adopt-all\n"
    assert renames.rename(text, _RENAMED) == (
        (
            "iglootools repo project run; iglootools repo pins adopt; "
            "iglootools workspace pins adopt\n"
        ),
        3,
    )


def test_candidates_are_the_tracked_files_naming_a_command(git_repo: Path) -> None:
    task = 'run = "uv run --no-sync iglootools common check-pins"\n'
    track(git_repo, "mise.toml", task)
    track(git_repo, "README.md", "# A project\n")
    track(git_repo, "uv.lock", "iglootools build\n")
    (git_repo / "notes.md").write_text("iglootools build\n", encoding="utf-8")
    assert renames.candidate_files(git_repo) == [git_repo / "mise.toml"]
