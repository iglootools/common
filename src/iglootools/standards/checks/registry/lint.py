"""The checks of the lint family, in the order they run."""

import re
from pathlib import Path

from iglootools.preflight import requirements
from iglootools.projectfacts.owncommands import in_environment
from iglootools.standards.checks.model import (
    Check,
    Context,
    Family,
    Files,
    Finder,
)
from iglootools.standards.checks.registry.declare import (
    DPRINT_FILES,
    MARKDOWN,
    PYTHON_FILES,
    RUMDL_FILES,
    command_check,
    iglootools_check,
)
from iglootools.standards.checks.registry.generators import generators_of
from iglootools.standards.checks.registry.locks import lint_lock, locks_of
from iglootools.standards.githubworkflows import lint as workflowlint

SETUP_FILES = (
    "mise.toml",
    "mise-tasks/**",
    "pyproject.toml",
    ".gitignore",
    "renovate.json",
    ".github/dependabot.yml",
    ".vscode/*.json",
    ".devcontainer/devcontainer.json",
    ".claude/settings.json",
    "tests/conftest.py",
)
"""The files `repo setup lint` reads (standards.setup.rules), Python files aside."""
SHELL_FILES = Files(("**/*.sh", "**/*.bash"), finder=Finder.SHELL)
GITHUB_ACTIONS_FILES = Files(workflowlint.ARBITRE_GLOBS)


def lint_checks(context: Context) -> list[Check]:
    """Return the lint checks that apply: the sources, what is generated, the setup."""
    return [
        *_source_checks(context),
        *_generated_checks(context),
        *_project_checks(context),
    ]


def _source_checks(context: Context) -> list[Check]:
    """Return the checks of what is written by hand: code, workflows and Markdown."""
    return [
        *(
            [
                command_check(
                    Family.LINT,
                    "fmt-ruff",
                    "Check that the Python is formatted",
                    *in_environment("ruff", "format", "--check", "."),
                    fix=(Family.FMT, "ruff"),
                    files=PYTHON_FILES,
                ),
            ]
            if context.is_python
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "fmt-dprint",
                    "Check that the JSON, TOML, YAML and Dockerfiles are formatted",
                    "dprint",
                    "check",
                    fix=(Family.FMT, "dprint"),
                    files=DPRINT_FILES,
                ),
            ]
            if context.has("dprint.json")
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "ruff",
                    "Lint the Python with ruff",
                    *in_environment("ruff", "check", "."),
                    files=PYTHON_FILES,
                ),
            ]
            if context.is_python
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "eslint",
                    "Lint with ESLint",
                    "pnpm",
                    "lint",
                    fix=(Family.FMT, "eslint"),
                ),
            ]
            if "lint" in context.scripts
            else []
        ),
        iglootools_check(
            Family.LINT,
            "shell",
            "Lint the tracked shell scripts with shellcheck",
            "repo",
            "shell",
            "lint",
            files=SHELL_FILES,
        ),
        *(
            [
                iglootools_check(
                    Family.LINT,
                    "github-actions",
                    "Lint the workflows, Dependabot config and actions with arbitre",
                    "repo",
                    "github-workflows",
                    "lint",
                    files=GITHUB_ACTIONS_FILES,
                ),
            ]
            if any(workflowlint.is_arbitre_file(Path(path)) for path in context.tracked)
            else []
        ),
        command_check(
            Family.LINT,
            "markdown",
            "Lint the Markdown with rumdl",
            "rumdl",
            "check",
            ".",
            fix=(Family.FMT, "rumdl"),
            files=RUMDL_FILES,
        ),
        iglootools_check(
            Family.LINT,
            "docs",
            "Check the Markdown against the documentation guidelines",
            "repo",
            "docs",
            "lint",
            files=Files((MARKDOWN,), context.settings.docs_lint_exclude),
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "types",
                    "Type-check the Python with ty",
                    *in_environment("ty", "check"),
                    files=_ty_files(context),
                ),
            ]
            if context.is_python
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "typecheck",
                    "Type-check with the package.json typecheck script",
                    "pnpm",
                    "typecheck",
                ),
            ]
            if "typecheck" in context.scripts
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "boundaries",
                    "Check the module boundaries (import-linter, in pyproject.toml)",
                    *in_environment("lint-imports"),
                ),
            ]
            if context.is_python and "importlinter" in context.tool
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "dead-code",
                    "Check for unused code with deadcode",
                    *in_environment("deadcode", *dead_code_paths(context)),
                    files=Files(
                        tuple(f"{path}/**/*.py" for path in dead_code_paths(context)),
                    ),
                ),
                iglootools_check(
                    Family.LINT,
                    "python",
                    "Check the Python for what the coding guidelines ask and ruff"
                    " cannot",
                    "repo",
                    "python",
                    "lint",
                    files=Files(("**/*.py",)),
                ),
            ]
            if context.is_python
            else []
        ),
    ]


def _generated_checks(context: Context) -> list[Check]:
    """Return the checks that a lock, or a generated or indexed file, is up to date."""
    return [
        *(lint_lock(*lock) for lock in locks_of(context)),
        *(
            iglootools_check(
                Family.LINT,
                name,
                f"Check that regenerating {what} changes nothing",
                *args,
                "--check",
                fix=(Family.GEN, name),
                files=files,
            )
            for name, what, args, files in generators_of(context)
        ),
        *(
            [
                iglootools_check(
                    Family.LINT,
                    "guideline-indexes",
                    "Check that every guideline is listed in its directory's index",
                    "common",
                    "guidelines",
                    "check-indexes",
                    files=Files(("guidelines/**",)),
                ),
            ]
            if context.is_common
            else []
        ),
    ]


def _project_checks(context: Context) -> list[Check]:
    """Return the checks of how the project is set up, and of its commits."""
    return [
        *(
            [
                command_check(
                    Family.LINT,
                    "renovate-config",
                    "Validate renovate.json with Renovate's validator, strictly",
                    "renovate-config-validator",
                    "--strict",
                    files=Files(("renovate.json",)),
                ),
            ]
            if context.has("renovate.json")
            else []
        ),
        *(
            [
                command_check(
                    Family.LINT,
                    "renovate-presets",
                    "Validate the Renovate presets with Renovate's validator, strictly",
                    "renovate-config-validator",
                    "--strict",
                    *context.settings.renovate_presets,
                    files=Files(context.settings.renovate_presets),
                ),
            ]
            if context.settings.renovate_presets
            else []
        ),
        iglootools_check(
            Family.LINT,
            "setup",
            "Check the project's files against the project-setup guidelines",
            "repo",
            "setup",
            "lint",
            files=Files(SETUP_FILES),
        ),
        *(
            []
            if context.is_common
            else [
                iglootools_check(
                    Family.LINT,
                    "common-pins",
                    "Check that the pins on iglootools/common agree",
                    "repo",
                    "pins",
                    "lint",
                ),
            ]
        ),
        iglootools_check(
            Family.LINT,
            "commits",
            "Check the branch's commit messages against the git guidelines",
            "repo",
            "commits",
            "lint",
            needs=(requirements.GIT,),
        ),
    ]


def _ty_files(context: Context) -> Files:
    """Return what ty reads: the Python under `[tool.ty.src]` include, or all."""
    include = context.tool.get("ty", {}).get("src", {}).get("include")
    if not include:
        return PYTHON_FILES
    return Files(
        tuple(
            f"{str(path).rstrip('/')}/**/*{suffix}"
            for path in include
            for suffix in (".py", ".pyi")
        ),
    )


def dead_code_paths(context: Context) -> tuple[str, ...]:
    """Return what deadcode scans: the setting, else package, tests, tools."""
    if context.settings.dead_code_paths is not None:
        return context.settings.dead_code_paths
    package = (
        context.tool.get("iglootools", {}).get("package")
        or re.sub(
            r"[-.]+",
            "_",
            str(context.pyproject.get("project", {}).get("name", "")),
        ).lower()
    )
    candidates = (
        "src/" if context.has("src/") else f"{package}/",
        "tests/",
        "tools/",
    )
    return tuple(path.rstrip("/") for path in candidates if context.has(path))
