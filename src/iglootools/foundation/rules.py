"""
The sections of iglootools/common's documents that settings and commands serve.

A rule is named by its document and heading, not by an identifier of its own: the
heading's anchor is the link, and `repo docs lint` fails a generated table whose link no
longer finds its heading, so a renamed heading is caught where it is cited.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath


@dataclass(frozen=True)
class Rule:
    """A section of a document in iglootools/common: its path from the root, heading."""

    document: PurePosixPath
    heading: str


def section(document: str, heading: str) -> Rule:
    """Return the rule at *heading* of *document*, a path from common's root."""
    return Rule(PurePosixPath(document), heading)


@dataclass(frozen=True)
class CodeRow:
    """
    A row of a rule-level check's table: its rule codes, and the sections they enforce.

    *note* is the row's cell in Markdown, whose links point at `({0})`, `({1})` and so
    on, the rules in their order, so the table keeps its wording and the code knows
    which section each code enforces.
    """

    codes: tuple[StrEnum, ...]
    rules: tuple[Rule, ...]
    note: str


def _guideline(path: str) -> PurePosixPath:
    return PurePosixPath("guidelines") / path


_USAGE = _guideline("iglootools-usage.md")
_IGLOOTOOLS_CLI = _guideline("project-setup/iglootools-cli.md")
_MISE = _guideline("project-setup/mise.md")
_PYTHON_TOOLING = _guideline("project-setup/python-tooling.md")
_PYPI = _guideline("project-setup/pypi-publishing.md")
_CLI_DEMO = _guideline("project-setup/cli-demo.md")
_SHARED_WORKFLOWS = _guideline("project-setup/shared-workflows.md")
_WORKFLOWS = _guideline("project-setup/workflows.md")
_LAYOUT = _guideline("documentation/layout.md")
_WORKFLOW = _guideline("coding/workflow.md")

# The sections the commands cite, one constant per section, shared by every command that
# applies it. Each command's --help ends with its own; tests/foundation/test_rules.py
# checks every heading is in its document.

RUN_THE_CHECKS = Rule(_MISE, "Run the checks through iglootools")
MISE_TASKS = Rule(
    _MISE,
    "Generate the mise tasks for the checks, where the project wants them",
)
TEST_RUNTIMES = Rule(
    _MISE,
    "Declare what the tests can run against as test runtimes",
)
REGENERATE_LOCKS = Rule(
    _MISE,
    "Regenerate every lock with `iglootools repo checks lock`",
)
TASK_REFERENCE = Rule(_MISE, "Generate the task reference from the task descriptions")
MISE_LOCK_CHECK = Rule(_MISE, "Check `mise.lock` in a scratch copy")
SHELLCHECK = Rule(_MISE, "Lint every shell script with shellcheck")
GATE_FORMATTING = Rule(
    _guideline("project-setup/formatting.md"),
    "Gate formatting with `lint-fmt` and `lint-markdown`",
)

CHECK_EACH_COMMIT = Rule(
    _WORKFLOW,
    "Check each commit with `iglootools repo checks preflight --quick`",
)
PREFLIGHT_BEFORE_REVIEW = Rule(
    _WORKFLOW,
    "Run `iglootools repo checks preflight` before review, and after a change it might"
    " break",
)
MERGE_WHEN_GREEN = Rule(
    _WORKFLOW,
    "Autonomous: merge when green, and report afterwards",
)
WATCH_THE_CHECKS = Rule(
    _WORKFLOW,
    "Watch the checks after each push, and fix what fails",
)
CLEAN_UP_BRANCHES = Rule(
    _WORKFLOW,
    "Clean up the branches and worktrees once the work has landed",
)
ADOPT_COMMON = Rule(
    _WORKFLOW,
    "Adopt each release of common in every project as soon as it is cut",
)
MERGE_COMMIT = Rule(
    _guideline("coding/git.md"),
    "Merge with a merge commit, not a squash merge or a rebase merge",
)
REBASE_BEFORE_REVIEW = Rule(
    _guideline("coding/git.md"),
    "Rebase and clean up before asking for review",
)
LINT_COMMITS = Rule(
    _guideline("coding/git.md"),
    "Check the messages with `lint-commits`",
)

COMMON_PINS = Rule(_IGLOOTOOLS_CLI, "Check that every pin on common agrees")
LINT_SETUP = Rule(_IGLOOTOOLS_CLI, "Check the project's setup with `lint-setup`")
SETTINGS = Rule(
    _IGLOOTOOLS_CLI,
    "Configure it in `[tool.iglootools]`, only where the defaults do not fit",
)
SHARED_COMMAND = Rule(_USAGE, "Use the shared command instead of a copied script")

GITHUB_SETTINGS = Rule(
    _guideline("project-setup/repository.md"),
    "Apply the shared GitHub settings with iglootools",
)
DEPENDENCY_AUTOMATION = Rule(
    _guideline("project-setup/dependency-automation.md"),
    "Split Renovate and Dependabot by job, not by ecosystem",
)

GENERATE_CALLERS = Rule(
    _SHARED_WORKFLOWS,
    "Generate the callers, and never edit one by hand",
)
LINK_CHECKER = Rule(
    _SHARED_WORKFLOWS,
    "Call the shared link checker instead of copying it",
)
RETRY_SCHEDULED = Rule(
    _SHARED_WORKFLOWS,
    "Retry a failed scheduled run by its type of failure",
)
LINT_WORKFLOWS = Rule(
    _WORKFLOWS,
    "Lint every workflow with arbitre and the iglootools rules",
)
BUILD_FROM_TAG = Rule(_WORKFLOWS, "Build what a release triggers from its tag")

CHECK_OUT_RELEASE = Rule(
    _PYPI,
    "Check out the released commit, with its history and tags",
)
BUILD_AND_VERIFY = Rule(_PYPI, "Build in CI, and verify before uploading")
REHEARSE_ON_TEST_PYPI = Rule(_PYPI, "Rehearse on Test PyPI with a throwaway version")
GUARD_ZERO_RELEASE = Rule(_PYTHON_TOOLING, "Guard against a `0.0.0` release")
INSTALL_TASKS = Rule(
    _PYTHON_TOOLING,
    "Keep `install` and `reinstall` as tasks over `mise deps`",
)
PYTHON_LINT = Rule(
    _PYTHON_TOOLING,
    "Check what ruff cannot with `repo checks lint python`",
)

GENERATE_REFERENCES = Rule(_LAYOUT, "Generate references from the code, and check them")
TABLE_OF_CONTENTS = Rule(
    _LAYOUT,
    "Give every document longer than two screens a generated table of contents",
)
DOCS_LINT = Rule(_LAYOUT, "Check the documents with `repo docs lint`")
CHECK_HOLDS_THE_RULE = Rule(
    _guideline("documentation/documents/guidelines.md"),
    "Let a check hold what a check can enforce",
)
SAY_WHICH_CHECK = Rule(
    _guideline("documentation/documents/guidelines.md"),
    "Say which check enforces the rule, or why none does",
)
GUIDELINE_INDEX = Rule(
    _guideline("documentation/documents/guidelines.md"),
    "Register a new or renamed guideline in its directory's index",
)

RECORD_DEMO = Rule(
    _CLI_DEMO,
    "Record with `iglootools repo demo record`, with the tools pinned",
)
SCRIPT_DEMO = Rule(_CLI_DEMO, "Script the session; do not record it by hand")
PUBLISH_DEMO = Rule(_CLI_DEMO, "Publish from a machine that can reach asciinema.org")
EMBED_DEMO = Rule(_CLI_DEMO, "Embed the cast at the top of the README")

WORK_ACROSS_PROJECTS = Rule(
    PurePosixPath("docs/usage.md"),
    "Work across the projects with `workspace` and `repo`",
)
THE_WORKSPACE = Rule(
    PurePosixPath("docs/setup-development-environment.md"),
    "The iglootools workspace",
)
CLEAN = Rule(
    _IGLOOTOOLS_CLI,
    "Clean up after development with `iglootools repo project clean`",
)
MACHINE_REQUIREMENTS = Rule(
    PurePosixPath("docs/usage.md"),
    "Check that your machine has what the commands need",
)
RELEASING_COMMON = Rule(PurePosixPath("docs/releasing-and-publishing.md"), "Releasing")
COMMON_OWN_GUIDELINES = Rule(
    PurePosixPath("docs/internals.md"),
    "How common applies its own guidelines",
)
COPIED_SKILLS = Rule(
    PurePosixPath("docs/internals.md"),
    "Why the skills are copied, and how",
)

# The sections only checks cite (iglootools.standards.checks.registry); the commands
# that run them cite the ones above.

RUFF = Rule(_PYTHON_TOOLING, "Lint and format with ruff")
TY = Rule(_PYTHON_TOOLING, "Type-check with ty, every rule an error, tests included")
BOUNDARIES = Rule(
    _PYTHON_TOOLING,
    "Declare module boundaries as import-linter contracts",
)
DEAD_CODE = Rule(_PYTHON_TOOLING, "Find unused code with deadcode")
UV_LOCK = Rule(
    _PYTHON_TOOLING,
    "Assert the lock in CI with `UV_LOCKED=1` and in `lint` with `uv lock --check`",
)
BUILD_BACKEND = Rule(_PYTHON_TOOLING, "Pin the build backend explicitly")
PARALLEL_TESTS = Rule(_PYTHON_TOOLING, "Run test suites in parallel with pytest-xdist")
ONE_TOOL_PER_FILE_TYPE = Rule(
    _guideline("project-setup/formatting.md"),
    "Use one tool per file type",
)
VALIDATE_RENOVATE = Rule(
    _guideline("project-setup/dependency-automation.md"),
    "Validate and preview the config with Renovate itself",
)
