from pathlib import Path

import pytest

from iglootools.adoption import renames
from tests.conftest import track


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            'run = "uv run --no-sync iglootools common check-pins"',
            'run = "uv run --no-sync iglootools repo pins lint"',
        ),
        (
            "fix with `iglootools common adopt`",
            "fix with `iglootools repo pins adopt`",
        ),
        (
            "iglootools common adopt-all --latest",
            "iglootools workspace pins adopt --latest",
        ),
        (
            "iglootools build --fix preflight",
            "iglootools repo project run --fix preflight",
        ),
        (
            'run = "uv run --no-sync iglootools github lint"',
            'run = "uv run --no-sync iglootools repo github-workflows lint"',
        ),
        (
            "uv run iglootools github checkout-release --tag",
            "uv run iglootools repo github-workflows checkout-release --tag",
        ),
        (
            "iglootools github link-report",
            "iglootools repo github-workflows link-report",
        ),
        (
            "iglootools github merge-when-green 7",
            "iglootools repo pull-requests merge-when-green 7",
        ),
        (
            "iglootools github prune-branches -n",
            "iglootools repo checkouts prune-branches -n",
        ),
        ("iglootools python build", "iglootools repo python build"),
        ("iglootools python clean", "iglootools repo project clean"),
        ("iglootools preflight --tasks", "iglootools doctor --tasks"),
        ("iglootools repo preflight-quick", "iglootools repo checks preflight --quick"),
        ("iglootools repo lint types", "iglootools repo checks lint types"),
        ("iglootools repo checks -o json", "iglootools repo checks list -o json"),
        ("iglootools repo ship", "iglootools repo pull-requests ship"),
        ("iglootools workspace sync", "iglootools workspace checkouts sync"),
        ("iglootools docs lints", "iglootools docs lints"),
        ("iglootools common release 2.5.0", "iglootools common release 2.5.0"),
        ("iglootools common adoption", "iglootools common adoption"),
    ],
)
def test_rename_replaces_whole_command_names_only(before: str, after: str) -> None:
    assert renames.rename(before)[0] == after


def test_a_new_name_is_left_as_it_is() -> None:
    for _, new in renames.RENAMED:
        assert renames.rename(new) == (new, 0)


def test_rename_counts_every_old_name() -> None:
    text = "iglootools build; iglootools common adopt; iglootools common adopt-all\n"
    assert renames.rename(text) == (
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
