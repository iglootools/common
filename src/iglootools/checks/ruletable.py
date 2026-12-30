"""The sections of common's guidelines each check enforces, for its Checked by lines."""

from iglootools import rules
from iglootools.checks.model import Check, Family
from iglootools.rules import Rule

_CHECK = rules.RUN_THE_CHECKS


CHECK_RULES: dict[tuple[Family, str], tuple[Rule, ...]] = {
    (Family.LINT, "fmt-ruff"): (rules.RUFF, rules.GATE_FORMATTING),
    (Family.LINT, "fmt-dprint"): (rules.ONE_TOOL_PER_FILE_TYPE, rules.GATE_FORMATTING),
    (Family.LINT, "ruff"): (
        rules.RUFF,
        rules.section(
            "guidelines/coding/general.md",
            "Keep functions short, at one level of abstraction",
        ),
        rules.section(
            "guidelines/coding/general.md",
            "Escape interpolated text, or keep it apart from markup",
        ),
        rules.section("guidelines/coding/general.md", "Comment why, never what"),
        rules.section(
            "guidelines/coding/general.md",
            "Document every public module, class and function",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Build a collection in one expression, not by appending",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Annotate every function, including its return type",
        ),
        rules.section("guidelines/coding/python.md", "Follow PEP 8 casing"),
        rules.section("guidelines/coding/python.md", "Name a class by its role"),
        rules.section(
            "guidelines/coding/python.md",
            "Catch only the exceptions you handle, and chain the ones you translate",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Never use `assert` for a check production depends on",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Open every resource in a `with` block",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Import at module level, and defer with `lazy import`",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Print through Rich, escaping interpolated text exactly once",
        ),
        rules.section(
            "guidelines/coding/testing.md",
            "Patch only in the three documented cases, and list each one",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/encoding-and-time.md",
            "Use UTF-8 and UTC everywhere",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/error-handling.md",
            "Surface every error; never swallow one",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/error-handling.md",
            "Raise or return the most specific error that describes the condition",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/error-handling.md",
            "Give an error every diagnostic needed to handle and report it",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            (
                "Never store a secret in cleartext; keep it in the environment's "
                "secret store"
            ),
        ),
    ),
    (Family.LINT, "eslint"): (),
    (Family.LINT, "shell"): (rules.SHELLCHECK,),
    (Family.LINT, "github-actions"): (
        rules.LINT_WORKFLOWS,
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            (
                "Never store a secret in cleartext; keep it in the environment's "
                "secret store"
            ),
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Keep secrets out of logs, output and history",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Pin every dependency to its content, and have CI assert the pin",
        ),
        rules.section(
            "guidelines/project-setup/formatting.md",
            "Format Renovate branches in CI",
        ),
        rules.section(
            "guidelines/project-setup/mise.md",
            "Give each workflow job one `ci-*` task",
        ),
        rules.section(
            "guidelines/project-setup/pypi-publishing.md",
            "Build in CI, and verify before uploading",
        ),
        rules.section(
            "guidelines/project-setup/shared-workflows.md",
            "Push the regenerated lock as the iglootools GitHub App",
        ),
        rules.section(
            "guidelines/project-setup/workflows.md",
            "Declare `permissions` on every job, at least privilege",
        ),
        rules.section(
            "guidelines/project-setup/workflows.md",
            "Pin every action to a commit SHA, with the tag in a trailing comment",
        ),
        rules.section(
            "guidelines/project-setup/workflows.md",
            "Turn the mise cache off in a job that releases or publishes",
        ),
        rules.section(
            "guidelines/project-setup/workflows.md",
            "Set `timeout-minutes` on every job",
        ),
    ),
    (Family.LINT, "markdown"): (rules.GATE_FORMATTING,),
    (Family.LINT, "docs"): (
        rules.DOCS_LINT,
        rules.section(
            "guidelines/documentation/documents/domain-architecture-internals.md",
            "Open with the problem, then the model at a glance",
        ),
        rules.section(
            "guidelines/documentation/documents/guidelines.md",
            "State the rule, then why, then the details",
        ),
        rules.section(
            "guidelines/documentation/documents/testing.md",
            "Keep the testing strategy in `docs/guidelines/testing.md`",
        ),
        rules.section(
            "guidelines/documentation/writing.md",
            "Keep what was decided or done, as it was at the time",
        ),
    ),
    (Family.LINT, "types"): (
        rules.TY,
        rules.section(
            "guidelines/coding/python.md",
            "Annotate every function, including its return type",
        ),
        rules.section(
            "guidelines/coding/python.md",
            "Raise every error, and handle every kind a caller catches",
        ),
    ),
    (Family.LINT, "typecheck"): (),
    (Family.LINT, "boundaries"): (
        rules.BOUNDARIES,
        rules.section(
            "guidelines/coding/cli.md",
            "Split a command into its CLI, a handler and the core",
        ),
        rules.section(
            "guidelines/coding/cli.md",
            "Report progress from the core through callbacks, and draw it in the CLI",
        ),
        rules.section(
            "guidelines/coding/cli.md",
            "Report errors and choose the exit code only in the CLI",
        ),
        rules.section(
            "guidelines/coding/general.md",
            "Keep cohesion high and coupling low, at every level",
        ),
        rules.section(
            "guidelines/coding/general.md",
            "Return data from the core, and render it in the external interface",
        ),
        rules.section(
            "guidelines/coding/general.md",
            "Report errors only in the external interface",
        ),
    ),
    (Family.LINT, "dead-code"): (rules.DEAD_CODE,),
    (Family.LINT, "python"): (
        rules.PYTHON_LINT,
        rules.section(
            "guidelines/coding/general.md",
            "Prefer pure functions and immutable data",
        ),
    ),
    (Family.LINT, "lock-mise"): (
        rules.MISE_LOCK_CHECK,
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Pin every dependency to its content, and have CI assert the pin",
        ),
    ),
    (Family.LINT, "lock-uv"): (
        rules.UV_LOCK,
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Pin every dependency to its content, and have CI assert the pin",
        ),
    ),
    (Family.LINT, "lock-build"): (
        rules.BUILD_BACKEND,
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Pin every dependency to its content, and have CI assert the pin",
        ),
    ),
    (Family.LINT, "lock-pnpm"): (rules.REGENERATE_LOCKS,),
    (Family.LINT, "guideline-indexes"): (rules.GUIDELINE_INDEX,),
    (Family.LINT, "renovate-config"): (rules.VALIDATE_RENOVATE,),
    (Family.LINT, "renovate-presets"): (rules.VALIDATE_RENOVATE,),
    (Family.LINT, "setup"): (
        rules.LINT_SETUP,
        rules.section(
            "guidelines/coding/testing.md",
            "Patch only in the three documented cases, and list each one",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Pin every dependency to its content, and have CI assert the pin",
        ),
        rules.section(
            "guidelines/cross-cutting-concerns/security.md",
            "Hold every update until its release is 14 days old",
        ),
        rules.section(
            "guidelines/project-setup/iglootools-cli.md",
            "Call it from one-line mise tasks",
        ),
        rules.section(
            "guidelines/project-setup/iglootools-cli.md",
            "Try a change from a local checkout before releasing it",
        ),
        rules.section(
            "guidelines/project-setup/mise.md",
            "Give each workflow job one `ci-*` task",
        ),
        rules.section(
            "guidelines/project-setup/pypi-publishing.md",
            "Derive the version from the git tag, never from `pyproject.toml`",
        ),
    ),
    (Family.LINT, "common-pins"): (rules.COMMON_PINS,),
    (Family.LINT, "commits"): (
        rules.LINT_COMMITS,
        rules.section(
            "guidelines/coding/git.md",
            "Fold rework into the commit it corrects",
        ),
        rules.section(
            "guidelines/review/audit.md",
            "Fold a fix with an origin into that commit; give the rest their own",
        ),
        rules.section(
            "guidelines/project-setup/pypi-publishing.md",
            "Let the release workflow pick the bump from conventional commits",
        ),
    ),
    (Family.FMT, "ruff-imports"): (rules.RUFF,),
    (Family.FMT, "ruff"): (rules.RUFF,),
    (Family.FMT, "eslint"): (),
    (Family.FMT, "dprint"): (rules.ONE_TOOL_PER_FILE_TYPE,),
    (Family.FMT, "rumdl"): (rules.ONE_TOOL_PER_FILE_TYPE,),
    (Family.GEN, "mise-tasks"): (rules.MISE_TASKS,),
    (Family.GEN, "workflows"): (
        rules.GENERATE_CALLERS,
        rules.RETRY_SCHEDULED,
        rules.section(
            "guidelines/project-setup/cli-demo.md",
            "Record the demo in CI on every release",
        ),
        rules.section(
            "guidelines/project-setup/formatting.md",
            "Format Renovate branches in CI",
        ),
        rules.section(
            "guidelines/project-setup/pypi-publishing.md",
            "Let the release workflow pick the bump from conventional commits",
        ),
        rules.section(
            "guidelines/project-setup/shared-workflows.md",
            "Declare permissions in the caller",
        ),
        rules.section(
            "guidelines/project-setup/shared-workflows.md",
            "Push the regenerated lock as the iglootools GitHub App",
        ),
        rules.section(
            "guidelines/project-setup/shared-workflows.md",
            "Call the shared release workflow",
        ),
        rules.section(
            "guidelines/project-setup/shared-workflows.md",
            "Call the shared demo recorder",
        ),
    ),
    (Family.GEN, "clidocs"): (rules.GENERATE_REFERENCES,),
    (Family.GEN, "depgraph"): (rules.GENERATE_REFERENCES,),
    (Family.GEN, "usage-table"): (rules.SHARED_COMMAND,),
    (Family.GEN, "settings-table"): (rules.SETTINGS,),
    (Family.GEN, "rule-tables"): (rules.CHECK_HOLDS_THE_RULE,),
    (Family.GEN, "checked-by"): (rules.SAY_WHICH_CHECK,),
    (Family.GEN, "project-hooks"): (rules.COMMON_OWN_GUIDELINES,),
    (Family.GEN, "project-skills"): (rules.COPIED_SKILLS,),
    (Family.GEN, "taskdocs"): (rules.TASK_REFERENCE,),
    (Family.GEN, "toc"): (rules.TABLE_OF_CONTENTS,),
    (Family.TEST, "pnpm"): (_CHECK,),
}
"""
The sections each built-in check enforces, by family and name.

A generator's lint cites what the generator does, and the lock family and the test
suites, which projects name, theirs: rules_of fills those in. ESLint and the
typecheck script cite none: they hold the code to the project's own configuration,
which no guideline of common states.
"""


_FAMILY_RULES: dict[Family, tuple[Rule, ...]] = {
    Family.LOCK: (rules.REGENERATE_LOCKS,),
    Family.TEST: (_CHECK, rules.PARALLEL_TESTS),
}


def rules_of(check: Check) -> tuple[Rule, ...]:
    """Return what *check* enforces; none when neither table names it."""
    named = CHECK_RULES.get((check.family, check.name))
    regenerated = (
        CHECK_RULES.get((Family.GEN, check.name))
        if check.fix == (Family.GEN, check.name)
        else None
    )
    return named or regenerated or _FAMILY_RULES.get(check.family, ())
