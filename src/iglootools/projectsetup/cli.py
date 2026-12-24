"""
How `repo lint-setup` and `workspace lint-setup` word what the setup rules find.

Neither command lives here: each is in its own group's cli module, and both print
through this one, so a finding reads the same at either scope.
"""

from collections.abc import Sequence
from pathlib import Path

import typer

from iglootools.cliwiring import warn
from iglootools.git.local import git
from iglootools.projectsetup import check, fixability, fixing, rules
from iglootools.projectsetup.fixability import ManualReason
from iglootools.projectsetup.rules import SetupFinding, SetupRule

_MESSAGES: dict[SetupRule, str] = {
    SetupRule.TASK_MISSING: "no {subject!r} task, which {expected} asks for",
    SetupRule.TASK_UNREACHED: (
        "{subject!r} is not run by {expected}: list a project's own task of a"
        " family under [tool.iglootools.tasks] (mise.md › Run the checks through"
        " iglootools)"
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
    SetupRule.PYTHON_VERSION: (
        "{subject} disagrees with the other Python version settings: expected "
        "{expected!r} (python-tooling.md)"
    ),
    SetupRule.BUILD_CONSTRAINTS: (
        "{subject} is not pinned in [tool.uv] build-constraint-dependencies "
        "(python-tooling.md)"
    ),
    SetupRule.BUILD_HASHES: (
        "{subject} is not committed, so the published build installs its backend"
        " unchecked: run `mise run lock-build` (python-tooling.md › Check the"
        " published build's backend against hashes)"
    ),
    SetupRule.TY_CONFIG: (
        "{subject}: expected {expected} (python-tooling.md › Type-check with ty)"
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
    SetupRule.CLAUDE_PLUGIN: (
        ".claude/settings.json {subject} (claude-code.md › Install ty-lsp at"
        " project scope wherever there is Python)"
    ),
    SetupRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no setup rule, or gives no reason"
    ),
    SetupRule.UV_INTERPRETER: (
        "{subject} is not {expected!r}: uv may build the venv on another interpreter"
        " (python-tooling.md › Pin uv to mise's interpreter)"
    ),
    SetupRule.DEPS_UV: (
        "{subject} should be {expected!r}: [deps.uv] installs the environment, and mise"
        " only sources it (python-tooling.md)"
    ),
    SetupRule.INSTALL_TASKS: (
        "task {subject!r} should run {expected!r} (python-tooling.md › Keep install"
        " and reinstall as tasks over mise deps)"
    ),
    SetupRule.PYTEST_XDIST: (
        "{subject!r} should run the tests in parallel, with pytest-xdist and -n auto"
        " (python-tooling.md › Run test suites in parallel)"
    ),
    SetupRule.FORMAT_TOOLS: "{subject} is not pinned in [tools] (formatting.md)",
    SetupRule.VERSIONING: (
        "{subject!r} is missing: the version comes from the git tag, guarded against"
        " 0.0.0 (python-tooling.md › Build with hatchling and uv-dynamic-versioning)"
    ),
    SetupRule.PACKAGING: (
        "[tool.hatch.build] {subject!r} is not set: say what the wheel and sdist ship,"
        " without .DS_Store (python-tooling.md › Tell hatchling what to package)"
    ),
    SetupRule.GIT_ENVIRONMENT: (
        "the code runs git, so tests/conftest.py clears git's variables in"
        " pytest_configure (python-tooling.md › Run the tests apart from the"
        " repository that starts them)"
    ),
    SetupRule.COMMUNITY_FILE: (
        "{subject} overrides the organization's (repository.md › Inherit the code of"
        " conduct and security policy)"
    ),
    SetupRule.DEPENDABOT_UV: (
        'lists no `package-ecosystem: "uv"` entry, though the project has a uv.lock'
        " (dependency-automation.md › Split Renovate and Dependabot by job)"
    ),
    SetupRule.DEPENDABOT_VERSION_UPDATES: (
        "the {subject!r} entry lets Dependabot open version updates, which are"
        " Renovate's: give it `open-pull-requests-limit: 0` (dependency-automation.md"
        " › Split Renovate and Dependabot by job)"
    ),
    SetupRule.FORMATTER_RECOMMENDED: (
        "names {subject} as a formatter, which .vscode/extensions.json does not"
        " recommend, so format-on-save does nothing without it (ide.md › Commit the"
        " extension set to .vscode/extensions.json)"
    ),
    SetupRule.DEVCONTAINER_EXTENSIONS: (
        "{subject}: install exactly the recommendations, as `iglootools repo"
        " adopt-common` rewrites the list (ide.md › Install the recommended"
        " extensions in the dev container)"
    ),
    SetupRule.DEVCONTAINER_SETTINGS: (
        "sets {subject}: keep VSCode settings in .vscode/settings.json, which the"
        " container reads with the workspace (ide.md › Install the recommended"
        " extensions in the dev container)"
    ),
    SetupRule.MISE_WRITES_SETTINGS: (
        "{subject} should be {expected}: mise-vscode would otherwise write each"
        " machine's tool paths into the committed file (ide.md › Never let"
        " hverlin.mise-vscode write .vscode/settings.json)"
    ),
    SetupRule.TY_EXTENSION: (
        "{subject}: VSCode reports types through ty's extension, as CI does"
        " (ide.md › Recommend ty's extension, and turn Pylance off)"
    ),
    SetupRule.DEMO_CAST: (
        "{subject} is a recording, kept out of git (cli-demo.md › Keep the cast out of"
        " git)"
    ),
    SetupRule.RUFF_CONFIG: (
        "[tool.ruff.lint] {subject} should hold {expected}, as common's does"
        " (python-tooling.md › Lint and format with ruff)"
    ),
    SetupRule.PATCHING_FIXTURE: (
        "{subject}: only the root tests/conftest.py defines a monkeypatch fixture, and"
        " it calls pytest.fail (python-tooling.md › Enforce the patching rule)"
    ),
    SetupRule.BOUNDARIES_CONFIG: (
        "[tool.importlinter] does not set {subject!r}, so lint-boundaries checks less"
        " than it should (python-tooling.md › Declare module boundaries as"
        " import-linter contracts)"
    ),
    SetupRule.DPRINT_CONFIG: (
        "{subject}: dprint formats JSON, TOML, YAML and Dockerfiles, and leaves alone"
        " Markdown, Python and what another tool writes in its own style"
        " (formatting.md)"
    ),
    SetupRule.RUMDL_CONFIG: (
        "{subject}: change rumdl's defaults as common's .rumdl.toml does, and keep it"
        " off front matter and generated documents (formatting.md)"
    ),
    SetupRule.MISE_LOCKFILE: (
        "{subject} should be {expected}, so mise.lock records every tool (mise.md ›"
        " Check mise.lock in a scratch copy)"
    ),
    SetupRule.RELEASE_AGE: (
        "{subject} should be {expected!r}, so a release is taken only once it is 14"
        " days old (security.md › Hold every update until its release is 14 days old)"
    ),
    SetupRule.RELEASE_AGE_EXCEPTION: (
        "{subject} = {expected!r} is past the hold: the release it lets in is now 14"
        " days old, so remove the entry and run `uv lock` (python-tooling.md › Hold"
        " uv's resolution 14 days with `exclude-newer`)"
    ),
    SetupRule.IMAGE_DIGEST: (
        "image {subject} is not pinned by digest: write it as"
        " <name>:<tag>@sha256:<digest> (containers.md › Pin every image by digest,"
        " with its tag in front)"
    ),
    SetupRule.FILE_TASK: (
        "{subject} should be {expected!r}: mise ignores a file task that is not"
        " executable, and runs a shell one without strict mode past its errors"
        " (mise.md › Put a multi-line task body in a file task)"
    ),
    SetupRule.RENOVATE_TOOL: (
        "{subject} should be pinned in [tools] with {expected}, or the validator"
        " accepts patterns Renovate rejects (dependency-automation.md › Validate and"
        " preview the config with Renovate itself)"
    ),
    SetupRule.EXTENSION_RECOMMENDED: (
        "does not recommend {subject}, which the project's tools need (ide.md ›"
        " Commit the extension set to .vscode/extensions.json)"
    ),
    SetupRule.FORMAT_ON_SAVE: (
        "{subject} should be {expected}, so a saved file is formatted as the fmt task"
        " formats it (ide.md › Format on save with the tools the tasks run)"
    ),
    SetupRule.IGLOOTOOLS_PIN: (
        "the dev dependency group does not pin {subject} as {expected!r}"
        " (iglootools-cli.md › Install it as a dev dependency)"
    ),
}


_REASONS: dict[ManualReason, str] = {
    ManualReason.PROJECT_DESIGN: "it depends on how the project is built",
    ManualReason.WRITTEN_REASON: "it needs a reason written by a person",
    ManualReason.NEW_PIN: "it needs a version or a digest looked up",
    ManualReason.LOSES_CONTENT: "the fix would delete something written by hand",
    ManualReason.GENERATED: "another command writes it",
}

FIX_OPTION = typer.Option(
    "--fix",
    help="Fix every finding with one right result, and report the rest.",
)
FIX_DRY_RUN_OPTION = typer.Option(
    "--dry-run",
    "-n",
    help="With --fix, say what would be fixed, and change nothing.",
)


def require_fix_or_exit(*, fix: bool, dry_run: bool) -> None:
    """Exit with a usage error when --dry-run comes without the --fix it needs."""
    if dry_run and not fix:
        warn("--dry-run needs --fix: without it, lint-setup changes nothing.")
        raise typer.Exit(2)


def read_source(root: Path) -> rules.ProjectSource:
    """Read what git tracks at *root*, for the rules and their fixes."""
    staged = [
        line.split(maxsplit=3) for line in git(root, "ls-files", "-s").splitlines()
    ]
    return rules.ProjectSource(
        root,
        frozenset(path for *_, path in staged),
        frozenset(path for mode, *_, path in staged if mode == rules.EXECUTABLE_MODE),
    )


def lint_project(root: Path) -> list[SetupFinding]:
    """Read the project at *root*, and return what it breaks."""
    return check.check_project(rules.read_project(read_source(root)))


def check_or_fix(
    root: Path,
    *,
    fix: bool,
    dry_run: bool,
) -> tuple[Sequence[SetupFinding], list[str]]:
    """
    Check the project at *root*, first making its fixes when *fix*, unless *dry_run*.

    Returns the findings left, and the lines to print.
    """
    if not fix:
        findings = lint_project(root)
        return findings, [format_finding(finding) for finding in findings]
    plan = fixing.plan_fixes(read_source(root))
    if not dry_run:
        fixing.write_fixes(root, plan)
    return plan.left, format_fix_plan(plan, dry_run=dry_run)


def format_fix_plan(plan: fixing.SetupFixPlan, *, dry_run: bool) -> list[str]:
    """Return a line per finding *plan* fixes, then per one it leaves, with why."""
    fixed = "[dry-run] Would fix" if dry_run else "Fixed"
    return [
        *(f"{fixed} {format_finding(finding)}" for finding in plan.fixed),
        *(f"{format_finding(finding)}{_why_left(finding)}" for finding in plan.left),
        *(
            [
                (
                    "Regenerate the locks with `mise run lock`, and format with"
                    " `mise run fmt`."
                ),
            ]
            if plan.changed and not dry_run
            else []
        ),
    ]


def _why_left(finding: SetupFinding) -> str:
    reason = fixability.reason_left(finding.rule)
    said = (
        _REASONS[reason]
        if reason is not None
        else "the file could not be edited safely"
    )
    return f" -- not fixed: {said}"


def format_finding(finding: SetupFinding) -> str:
    """Return the line reporting *finding*, as `path:line: message [rule]`."""
    message = _MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
    )
    return f"{finding.path.as_posix()}:{finding.line}: {message} [{finding.rule}]"
