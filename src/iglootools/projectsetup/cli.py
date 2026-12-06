"""
How `repo lint-setup` and `workspace lint-setup` word what the setup rules find.

Neither command lives here: each is in its own group's cli module, and both print
through this one, so a finding reads the same at either scope.
"""

from pathlib import Path

from iglootools.github.local import git
from iglootools.projectsetup import rules
from iglootools.projectsetup.rules import SetupFinding, SetupRule

_MESSAGES: dict[SetupRule, str] = {
    SetupRule.TASK_MISSING: "no {subject!r} task: every project has one (mise.md)",
    SetupRule.TASK_UNREACHED: (
        "{expected!r} does not run {subject!r}: a family task runs every member, "
        "and each preflight runs lint (mise.md)"
    ),
    SetupRule.TASK_NAME: (
        "task {subject!r} is named outside the families: rename it (mise.md)"
    ),
    SetupRule.MULTI_LINE_TASK: (
        "task {subject!r} runs several commands: move them to a file task under "
        "mise-tasks/ (mise.md)"
    ),
    SetupRule.BARE_TOOL: (
        "{subject} runs bare: write {expected!r} (python-tooling.md)"
    ),
    SetupRule.LOCK_UV_TASK: (
        "uv.lock is never checked: add a lint-lock-uv task running `uv lock --check` "
        "(python-tooling.md)"
    ),
    SetupRule.PYTHON_VERSION: (
        "{subject} disagrees with the other Python version settings: expected "
        "{expected!r} (python-tooling.md)"
    ),
    SetupRule.BUILD_CONSTRAINTS: (
        "{subject} is not pinned in [tool.uv] build-constraint-dependencies "
        "(python-tooling.md)"
    ),
    SetupRule.PYRIGHT_CONFIG: (
        "[tool.pyright] {subject}: expected {expected} (python-tooling.md)"
    ),
    SetupRule.PATCHING_BAN: (
        "ruff's banned-api does not ban {subject} (python-tooling.md)"
    ),
    SetupRule.IGNORE_IMPORTS_REASON: (
        "ignore_imports entry {subject} gives no reason in a comment "
        "(python-tooling.md)"
    ),
    SetupRule.GITIGNORE_ENTRY: "{subject} is not ignored (repository.md)",
    SetupRule.RENOVATE_PRESET: (
        "{subject} is not extended, pinned to a release (dependency-automation.md)"
    ),
    SetupRule.CLAUDE_PLUGIN: (".claude/settings.json: {subject} (claude-code.md)"),
    SetupRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no setup rule, or gives no reason"
    ),
    SetupRule.TOOLCHAIN_DEPENDENCY: (
        'task {subject!r} runs a command without `depends = ["{expected}"]`, so a'
        " missing tool or stale environment fails it unexplained (mise.md)"
    ),
}


def lint_project(root: Path) -> list[SetupFinding]:
    """Read the project at *root*, and return what it breaks."""
    tracked = git(root, "ls-files").splitlines()
    return rules.check_project(rules.read_project(root, tracked))


def format_finding(finding: SetupFinding) -> str:
    """Return the line reporting *finding*, as `path:line: message [rule]`."""
    message = _MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
    )
    return f"{finding.path.as_posix()}:{finding.line}: {message} [{finding.rule}]"
