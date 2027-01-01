"""
The plugin's SessionStart hook puts every guideline index in the session.

That every guideline is listed in an index is checked by the lint-guideline-indexes
task, `iglootools common guidelines check-indexes`.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.conftest import commit, git

ROOT = Path(__file__).resolve().parents[1]
GUIDELINES = ROOT / "guidelines"
HOOK = ROOT / "hooks" / "load-guideline-indexes.sh"
DIRECTORIES = sorted(path.name for path in GUIDELINES.iterdir() if path.is_dir())


def test_the_hook_emits_every_index(tmp_path: Path) -> None:
    result = subprocess.run(
        ["bash", str(HOOK)],
        env={
            **os.environ,
            "CLAUDE_PLUGIN_ROOT": str(ROOT),
            "CLAUDE_PROJECT_DIR": str(tmp_path),
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    indexes = [GUIDELINES / "README.md"] + [
        GUIDELINES / name / "README.md" for name in DIRECTORIES
    ]
    missing = [
        index.relative_to(ROOT).as_posix()
        for index in indexes
        if index.read_text(encoding="utf-8") not in result.stdout
    ]
    assert not missing, f"the hook does not emit {missing}"
    assert "ERROR:" not in result.stdout


def test_wired_in_common_it_reads_the_indexes_from_the_project() -> None:
    env = {
        key: value for key, value in os.environ.items() if key != "CLAUDE_PLUGIN_ROOT"
    }
    result = subprocess.run(
        ["bash", str(HOOK)],
        env={**env, "CLAUDE_PROJECT_DIR": str(ROOT)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert f"## Index of {GUIDELINES}/\n" in result.stdout
    assert "ERROR:" not in result.stdout


CLEAN_BRANCH = ROOT / "hooks" / "remind-clean-branch.sh"


def _reminder(repo: Path, command: str) -> str:
    event = json.dumps({"tool_input": {"command": command}})
    return subprocess.run(
        ["bash", str(CLEAN_BRANCH)],
        input=event,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo), "CLAUDE_PLUGIN_ROOT": "/p"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout


@pytest.mark.parametrize(
    "command",
    ["git push", "git push -u origin feat/x", "cd x && git push --force-with-lease"],
)
def test_pushing_a_branch_asks_for_the_reviewer_s_read_first(
    git_repo: Path,
    command: str,
) -> None:
    subprocess.run(
        ["git", "-C", str(git_repo), "switch", "-q", "-c", "feat/x"],
        check=True,
    )
    context = json.loads(_reminder(git_repo, command))["hookSpecificOutput"]
    assert context["hookEventName"] == "PreToolUse"
    assert "Before pushing feat/x" in context["additionalContext"]
    assert "/p/guidelines/coding/git.md" in context["additionalContext"]


@pytest.mark.parametrize("command", ["git status", "git pushd", "gh pr view"])
def test_other_commands_get_no_reminder(git_repo: Path, command: str) -> None:
    subprocess.run(
        ["git", "-C", str(git_repo), "switch", "-q", "-c", "feat/x"],
        check=True,
    )
    assert _reminder(git_repo, command) == ""


def test_pushing_the_default_branch_gets_no_reminder(git_repo: Path) -> None:
    subprocess.run(
        ["git", "-C", str(git_repo), "switch", "-q", "-c", "main"],
        check=True,
    )
    assert _reminder(git_repo, "git push") == ""


PR_DESCRIPTION = ROOT / "hooks" / "remind-pr-description.sh"


def _fake_gh(tmp_path: Path, number: str) -> Path:
    """Return a directory with a `gh` printing *number* as the open pull request."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f"#!/usr/bin/env bash\nprintf '%s' '{number}'\n", encoding="utf-8")
    gh.chmod(0o755)
    return bin_dir


def _description_reminder(repo: Path, command: str, bin_dir: Path) -> str:
    event = json.dumps({"tool_input": {"command": command}})
    return subprocess.run(
        ["bash", str(PR_DESCRIPTION)],
        input=event,
        env={
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "CLAUDE_PROJECT_DIR": str(repo),
            "CLAUDE_PLUGIN_ROOT": "/p",
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout


def test_a_push_to_a_pull_request_asks_to_check_its_description(
    git_repo: Path,
    tmp_path: Path,
) -> None:
    subprocess.run(
        ["git", "-C", str(git_repo), "switch", "-q", "-c", "feat/x"],
        check=True,
    )
    output = _description_reminder(git_repo, "git push", _fake_gh(tmp_path, "42"))
    context = json.loads(output)["hookSpecificOutput"]
    assert context["hookEventName"] == "PostToolUse"
    assert "#42" in context["additionalContext"]
    assert "/p/guidelines/coding/git.md" in context["additionalContext"]


def test_a_push_without_an_open_pull_request_gets_no_reminder(
    git_repo: Path,
    tmp_path: Path,
) -> None:
    subprocess.run(
        ["git", "-C", str(git_repo), "switch", "-q", "-c", "feat/x"],
        check=True,
    )
    assert _description_reminder(git_repo, "git push", _fake_gh(tmp_path, "")) == ""


def test_other_commands_get_no_description_reminder(
    git_repo: Path,
    tmp_path: Path,
) -> None:
    bin_dir = _fake_gh(tmp_path, "42")
    assert _description_reminder(git_repo, "git status", bin_dir) == ""


AUDIT_PR = ROOT / "hooks" / "remind-audit-pr.sh"


def _audit_reminder(repo: Path, command: str) -> str:
    event = json.dumps({"tool_input": {"command": command}})
    return subprocess.run(
        ["bash", str(AUDIT_PR)],
        input=event,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout


@pytest.mark.parametrize(
    "command",
    ["gh pr create --fill", "gh pr ready", "gh pr merge 3"],
)
def test_an_unaudited_pull_request_reminds_only_the_user(
    git_repo: Path,
    command: str,
) -> None:
    commit(git_repo, "first")
    reminder = json.loads(_audit_reminder(git_repo, command))
    head = git(git_repo, "rev-parse", "--short", "HEAD").strip()
    assert f"covers {head}" in reminder["systemMessage"]
    assert "hookSpecificOutput" not in reminder


def test_a_pull_request_audited_at_head_gets_no_audit_reminder(git_repo: Path) -> None:
    commit(git_repo, "first")
    head = git(git_repo, "rev-parse", "HEAD").strip()
    audits = git_repo / ".iglootools" / "audits"
    audits.mkdir(parents=True)
    (audits / "report.md").write_text(
        f"Scope: 1 commits, origin/main..{head[:12]}\n",
        encoding="utf-8",
    )
    assert _audit_reminder(git_repo, "gh pr create --fill") == ""


def test_other_commands_get_no_audit_reminder(git_repo: Path) -> None:
    commit(git_repo, "first")
    assert _audit_reminder(git_repo, "gh pr view") == ""


SUBAGENT_BRIEF = ROOT / "hooks" / "brief-subagent.sh"


def _brief(project: Path) -> str:
    output = subprocess.run(
        ["bash", str(SUBAGENT_BRIEF)],
        input=json.dumps({"hook_event_name": "SubagentStart", "agent_type": "Explore"}),
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(project),
            "CLAUDE_PLUGIN_ROOT": str(ROOT),
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout
    context = json.loads(output)["hookSpecificOutput"]
    assert context["hookEventName"] == "SubagentStart"
    return str(context["additionalContext"])


def test_a_subagent_is_pointed_at_every_index(tmp_path: Path) -> None:
    brief = _brief(tmp_path)
    indexes = [GUIDELINES / "README.md"] + [
        GUIDELINES / name / "README.md" for name in DIRECTORIES
    ]
    assert [str(index) for index in indexes if str(index) not in brief] == []


def test_a_subagent_is_pointed_at_the_project_s_guidelines(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guidelines.md").write_text("# Guidelines\n", encoding="utf-8")
    assert f"{tmp_path}/docs/guidelines.md" in _brief(tmp_path)


def test_a_subagent_finds_a_shared_guideline_named_by_a_relative_path(
    tmp_path: Path,
) -> None:
    brief = _brief(tmp_path)
    assert f"The shared ones are in {GUIDELINES}/" in brief
    assert "whichever repository you work on" in brief


def test_an_auditor_is_not_told_to_skip_the_guidelines(tmp_path: Path) -> None:
    brief = _brief(tmp_path)
    assert "If you audit or review, read in full" in brief
    assert "If you cannot read a guideline you need, say which one" in brief


def test_a_subagent_sent_to_another_repository_follows_its_guidelines(
    tmp_path: Path,
) -> None:
    assert "its own guidelines apply instead of this project's" in _brief(tmp_path)
