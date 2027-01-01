from pathlib import Path

from iglootools.tools.git.commitlog import LOG_FORMAT, parse_log
from tests.conftest import git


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
