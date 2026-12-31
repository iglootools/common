from pathlib import Path

import pytest
from typer.testing import CliRunner

from iglootools.cli import app
from iglootools.foundation.versions import CommitSha
from iglootools.tools.git.commitlint import (
    LOG_FORMAT,
    Commit,
    CommitRule,
    check_commits,
    is_stable,
    parse_log,
)
from tests.conftest import git


def _rules(
    subject: str,
    body: str = "",
    *,
    stable: bool = False,
    files: tuple[str, ...] = (),
    published: tuple[str, ...] = (),
) -> list[CommitRule]:
    commit = Commit(CommitSha("a" * 40), subject, body, files)
    return [f.rule for f in check_commits([commit], stable=stable, published=published)]


@pytest.mark.parametrize(
    "subject",
    [
        "feat: add a command",
        "fix(cli): exit 2 on a bad option",
        "style: format the Markdown",
        "revert: put the old parser back",
        "chore(deps): update dprint to 0.50",
    ],
)
def test_a_conventional_subject_passes(subject: str) -> None:
    assert _rules(subject) == []


@pytest.mark.parametrize(
    "subject",
    ["Add a command", "feature: add a command", "feat:add", "feat add", "wip"],
)
def test_a_subject_without_a_listed_type_is_no_conventional_commit(
    subject: str,
) -> None:
    assert _rules(subject) == [CommitRule.CONVENTIONAL_COMMIT]


@pytest.mark.parametrize(
    "subject",
    ["fixup! feat: add a command", "squash! fix: x", "amend! docs: y"],
)
def test_a_fixup_is_reported_as_unfolded_only(subject: str) -> None:
    assert _rules(subject) == [CommitRule.UNFOLDED_FIXUP]


def test_a_subject_of_72_characters_passes() -> None:
    assert _rules("feat: " + "a" * 66) == []


def test_a_subject_longer_than_72_characters_is_reported() -> None:
    assert _rules("feat: " + "a" * 67) == [CommitRule.SUBJECT_LENGTH]


def test_a_subject_ending_with_a_period_is_reported() -> None:
    assert _rules("fix: exit 2 on a bad option.") == [CommitRule.SUBJECT_PERIOD]


def test_a_bang_before_1_0_0_is_reported() -> None:
    assert _rules("feat!: rename the command") == [CommitRule.BREAKING_BEFORE_1]
    assert _rules("feat(cli)!: rename") == [CommitRule.BREAKING_BEFORE_1]


def test_a_breaking_footer_before_1_0_0_is_reported() -> None:
    body = "Renames sync.\n\nBREAKING CHANGE: sync is now pull."
    assert _rules("feat: rename sync", body) == [CommitRule.BREAKING_BEFORE_1]


def test_a_break_after_1_0_0_passes() -> None:
    assert _rules("feat!: rename", "BREAKING-CHANGE: x", stable=True) == []


def test_breaking_change_mid_line_is_no_footer() -> None:
    assert _rules("docs: explain", "No BREAKING CHANGE: here.") == []


@pytest.mark.parametrize(
    "subject",
    ["docs: fix a date", "docs(content): add a page", "docs!: rewrite"],
)
def test_a_docs_commit_changing_a_published_file_is_reported(subject: str) -> None:
    files = ("docs/architecture.md", "content/6.events/1.index.md")
    rules = _rules(subject, files=files, published=("content/**",))
    assert CommitRule.DOCS_PUBLISHED in rules


def test_a_docs_commit_changing_only_the_projects_documents_passes() -> None:
    files = ("docs/architecture.md", "README.md")
    assert _rules("docs: explain", files=files, published=("content/**",)) == []


def test_a_fix_changing_a_published_file_passes() -> None:
    files = ("content/6.events/1.index.md",)
    assert (
        _rules("fix(content): correct a date", files=files, published=("content/**",))
        == []
    )


def test_without_published_globs_a_docs_commit_passes() -> None:
    assert _rules("docs: fix a date", files=("content/a.md",)) == []


@pytest.mark.parametrize(
    ("tags", "stable"),
    [
        ([], False),
        (["v0.9.3"], False),
        (["v0.9.3", "v1.0.0"], True),
        (["plugin--v2.1.0"], True),
        (["v1.0.0-rc.1", "latest"], False),
    ],
)
def test_a_project_is_stable_from_a_1_0_0_release_tag(
    tags: list[str],
    *,
    stable: bool,
) -> None:
    assert is_stable(tags) is stable


def _commit(checkout: Path, message: str) -> None:
    git(
        checkout,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        message,
    )


def test_parse_log_reads_subjects_and_multi_line_bodies(git_repo: Path) -> None:
    _commit(git_repo, "feat: one")
    _commit(git_repo, "fix: two\n\nWhy it broke.\n\nMore.")
    (git_repo / "page.md").write_text("page", encoding="utf-8")
    git(git_repo, "add", "page.md")
    _commit(git_repo, "docs: three")
    log = git(git_repo, "log", "--name-only", f"--format={LOG_FORMAT}")
    assert [(c.subject, c.body, c.files) for c in parse_log(log)] == [
        ("docs: three", "", ("page.md",)),
        ("fix: two", "Why it broke.\n\nMore.", ()),
        ("feat: one", "", ()),
    ]


def _lint(checkout: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app,
        ["--root", str(checkout), "repo", "commits", "lint", *args],
    )
    return result.exit_code, result.output


def test_lint_commits_checks_only_the_branch(clone: Path) -> None:
    git(clone, "remote", "set-head", "origin", "main")
    git(clone, "switch", "-q", "-c", "feat/x")
    _commit(clone, "feat: add x")
    _commit(clone, "fixup! feat: add x")
    status, output = _lint(clone)
    assert status == 1
    assert "[unfolded-fixup]" in output
    assert "'first'" not in output


def test_lint_commits_fails_a_docs_commit_to_a_published_file(clone: Path) -> None:
    git(clone, "remote", "set-head", "origin", "main")
    git(clone, "switch", "-q", "-c", "fix/date")
    (clone / "content").mkdir()
    (clone / "content" / "event.md").write_text("June", encoding="utf-8")
    git(clone, "add", "content")
    _commit(clone, "docs: correct the event's date")
    assert _lint(clone)[0] == 0
    status, output = _lint(clone, "--published", "content/**")
    assert status == 1
    assert "[docs-published]" in output


def test_lint_commits_passes_with_a_note_without_the_base(clone: Path) -> None:
    status, output = _lint(clone, "--base", "origin/missing")
    assert status == 0
    assert "No origin/missing in this checkout" in output
