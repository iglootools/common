"""
Every check a project can run, by family, and which apply to a given project.

A check is declared once here: its family, its name, what it needs, and how it runs.
Which apply follows from the project's files (a package, a lock file, a package.json
script) and its `[tool.iglootools]` settings, so the same names run the same checks in
every project, and a project lists only what is its own: test suites, and its own mise
tasks per family (mise.md › Run the checks through iglootools).
"""

import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from iglootools.checks.model import (
    TOOLCHAIN,
    Check,
    Context,
    Family,
    Files,
    Finder,
    Kind,
)
from iglootools.checks.ruletable import rules_of
from iglootools.githubworkflows import generate, lint as workflowlint
from iglootools.preflight import requirements
from iglootools.preflight.requirements import Requirement
from iglootools.project import (
    Runtime,
    Runtimes,
    Suite,
)

LOCKING = (requirements.GIT, requirements.MISE)
"""What regenerating a lock needs: not the dependencies, which it is how to fix."""
NEEDS = {"docker": requirements.DOCKER}
"""What a test suite or runtime can name in `needs`, beyond the toolchain."""
RUNTIME_OPTION = "--test-runtime"
"""
Selects the test runtime, by its name: of `repo test` and `preflight`, and of pytest,
where the project's conftest.py defines it.
"""


PYTHON_FILES = Files(("**/*.py", "**/*.pyi"))
MARKDOWN = "**/*.md"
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
"""The files `repo lint-setup` reads (projectsetup.rules), Python files aside."""
SHELL_FILES = Files(("**/*.sh", "**/*.bash"), finder=Finder.SHELL)
GITHUB_ACTIONS_FILES = Files(workflowlint.ARBITRE_GLOBS)
DPRINT_FILES = Files((), finder=Finder.DPRINT)
RUMDL_FILES = Files((MARKDOWN,), finder=Finder.RUMDL)


def _iglootools(
    family: Family,
    name: str,
    description: str,
    *args: str,
    fix: str | None = None,
    needs: tuple[Requirement, ...] = TOOLCHAIN,
    files: Files | None = None,
) -> Check:
    return Check(
        family,
        name,
        description,
        Kind.IGLOOTOOLS,
        args,
        needs,
        fix,
        files=files,
    )


def _command(
    family: Family,
    name: str,
    description: str,
    *argv: str,
    fix: str | None = None,
    files: Files | None = None,
) -> Check:
    return Check(family, name, description, Kind.COMMAND, argv, fix=fix, files=files)


def _uv(*argv: str) -> tuple[str, ...]:
    """Return *argv* run in the project's environment, as installed."""
    return ("uv", "run", "--no-sync", *argv)


def workflow_facts(context: Context) -> generate.Facts:
    """Return what decides which workflows the project generates from common's."""
    return generate.Facts(
        tracked=context.tracked,
        builds_package=context.builds_package,
        is_common=context.is_common,
        demo_script=context.settings.demo_script,
        demo_apt_packages=context.settings.demo_apt_packages,
        hand_written=context.settings.hand_written_workflows,
        link_paths=context.settings.link_paths,
        retried=tuple(policy.workflow for policy in context.settings.retries),
    )


def _generators(context: Context) -> list[tuple[str, str, tuple[str, ...], Files]]:
    """Return each generator that applies: name, what, arguments, files it writes."""
    workflows = generate.wanted(workflow_facts(context))
    architecture = context.root / "docs/architecture.md"
    cli_reference = (
        context.tool.get("iglootools", {})
        .get("docs", {})
        .get(
            "cli-reference",
            "docs/cli-reference.md",
        )
    )
    return [
        (
            "mise-tasks",
            "the iglootools tasks in mise.toml",
            ("repo", "mise-tasks"),
            Files(("mise.toml",)),
        ),
        *(
            [
                (
                    "workflows",
                    "the workflows generated from iglootools/common's templates",
                    ("github-workflows", "generate"),
                    Files(
                        tuple(
                            (generate.WORKFLOWS_DIR / template.name).as_posix()
                            for template in workflows
                        ),
                    ),
                ),
            ]
            if workflows
            else []
        ),
        *(
            [
                (
                    "clidocs",
                    "the CLI reference",
                    ("docs", "cli"),
                    Files((cli_reference,)),
                ),
            ]
            if context.builds_package and (context.root / cli_reference).is_file()
            else []
        ),
        *(
            [
                (
                    "depgraph",
                    "the module graph in docs/architecture.md",
                    ("docs", "depgraph"),
                    Files(("docs/architecture.md",)),
                ),
            ]
            if context.builds_package
            and architecture.is_file()
            and "<!-- BEGIN MODULE OVERVIEW" in architecture.read_text(encoding="utf-8")
            else []
        ),
        *(
            [
                (
                    "usage-table",
                    "the command table in guidelines/iglootools-usage.md",
                    ("common", "usage-table"),
                    Files(("guidelines/iglootools-usage.md",)),
                ),
                (
                    "settings-table",
                    "the settings table in guidelines/project-setup/iglootools-cli.md",
                    ("common", "settings-table"),
                    Files(("guidelines/project-setup/iglootools-cli.md",)),
                ),
                (
                    "rule-tables",
                    "the rule tables of the rule-level checks",
                    ("common", "rule-tables"),
                    Files(
                        (
                            "guidelines/project-setup/iglootools-cli.md",
                            "guidelines/coding/git.md",
                            "guidelines/documentation/layout.md",
                            "guidelines/project-setup/workflows.md",
                            "guidelines/project-setup/python-tooling.md",
                        ),
                    ),
                ),
                (
                    "checked-by",
                    "the Checked by paragraphs of the guidelines' rules",
                    ("common", "checked-by"),
                    Files(("guidelines/**/*.md",)),
                ),
                (
                    "project-hooks",
                    "the hooks in .claude/settings.json",
                    ("common", "project-hooks"),
                    Files((".claude/settings.json",)),
                ),
                (
                    "project-skills",
                    "the copies of the plugin's skills and agents under .claude/",
                    ("common", "project-skills"),
                    Files(
                        (".claude/skills/**", ".claude/agents/**", ".claude/audit/**"),
                    ),
                ),
            ]
            if context.is_common
            else []
        ),
        (
            "taskdocs",
            "the task reference in docs/building-and-testing.md",
            ("docs", "tasks"),
            Files(("docs/building-and-testing.md",)),
        ),
        (
            "toc",
            "the tables of contents in the Markdown",
            ("docs", "toc"),
            Files((MARKDOWN,), context.settings.toc_exclude),
        ),
    ]


def _locks(context: Context) -> list[tuple[str, str, str]]:
    """Return each lock the project has: name, its file, what it is made from."""
    return [
        (name, lockfile, manifest)
        for name, lockfile, manifest in (
            ("mise", "mise.lock", "mise.toml"),
            ("uv", "uv.lock", "pyproject.toml"),
            ("build", "build-constraints.txt", "pyproject.toml"),
            ("pnpm", "pnpm-lock.yaml", "package.json"),
        )
        if context.has(lockfile)
    ]


def _lint_lock(name: str, lockfile: str, manifest: str) -> Check:
    description = f"Check that {lockfile} is up to date with {manifest}"
    fix = f"lock-{name}"
    files = Files((lockfile, manifest))
    match name:
        case "mise":
            return _iglootools(
                Family.LINT,
                "lock-mise",
                description,
                "mise",
                "lock-check",
                fix=fix,
                files=files,
            )
        case "build":
            return _iglootools(
                Family.LINT,
                "lock-build",
                description,
                "repo",
                "lock-build-check",
                fix=fix,
                needs=LOCKING,
                files=files,
            )
        case "uv":
            return _command(
                Family.LINT,
                "lock-uv",
                description,
                "uv",
                "lock",
                "--check",
                fix=fix,
                files=files,
            )
        case _:
            return _command(
                Family.LINT,
                f"lock-{name}",
                description,
                "pnpm",
                "install",
                "--lockfile-only",
                "--frozen-lockfile",
                fix=fix,
                files=files,
            )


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


def suites(context: Context) -> tuple[Suite, ...]:
    """Return the pytest suites: the settings', else one running every test."""
    if not (context.is_python and context.has("tests/")):
        return ()
    return context.settings.suites or (
        Suite("pytest", (), (), "auto", quick=True, needs=()),
    )


def _runtime(context: Context) -> Runtime | None:
    """
    Return the test runtime asked for, or the default; None if the project has none.

    Raises UnknownRuntimeError for a name the project does not declare.
    """
    match context.settings.runtimes, context.runtime:
        case None, None:
            return None
        case Runtimes(default=default), None:
            return default
        case runtimes, name:
            known = runtimes.all if runtimes is not None else ()
            for runtime in known:
                if runtime.name == name:
                    return runtime
            raise UnknownRuntimeError(name, [runtime.name for runtime in known])


def _requirements(owner: str, needs: tuple[str, ...]) -> tuple[Requirement, ...]:
    """Return what *needs* name; raises UnknownNeedError, naming their *owner*."""
    unknown = [need for need in needs if need not in NEEDS]
    if unknown:
        raise UnknownNeedError(owner, unknown[0])
    return tuple(NEEDS[need] for need in needs)


def _suite(suite: Suite, runtime: Runtime | None) -> Check:
    """Return the check of *suite*, on *runtime* if it is one that runs on any."""
    on = runtime if suite.on_runtime else None
    needs = _requirements(f"suite {suite.name!r}", suite.needs)
    if on is not None:
        needs += _requirements(f"runtime {on.name!r}", on.needs)
    paths = " and ".join(suite.paths) or "every test"
    where = f" (on {on.name}, or {RUNTIME_OPTION})" if on is not None else ""
    return Check(
        Family.TEST,
        suite.name,
        f"Run the {suite.name} tests: {paths}{where}",
        Kind.COMMAND,
        _uv(
            "pytest",
            *suite.paths,
            *(f"--ignore={path}" for path in suite.ignore),
            "-n",
            suite.workers,
            "-v",
            *((RUNTIME_OPTION, on.name) if on is not None else ()),
        ),
        (*TOOLCHAIN, *needs),
        quick=suite.quick,
        on_runtime=on is not None,
    )


class UnknownNeedError(ValueError):
    """A test suite or runtime names, in `needs`, what no requirement checks."""

    def __init__(self, owner: str, need: str) -> None:
        """Build the error from the suite or runtime, and what it needs."""
        super().__init__(f"{owner} needs {need!r}, not one of: {', '.join(NEEDS)}")
        self.owner = owner
        self.need = need


class UnknownRuntimeError(ValueError):
    """A test runtime the project does not declare was asked for."""

    def __init__(self, name: str | None, known: Sequence[str]) -> None:
        """Build the error from the name asked for and those the project declares."""
        super().__init__(f"no test runtime {name!r}")
        self.name = name
        self.known = tuple(known)


def built_in(context: Context) -> list[Check]:
    """Return iglootools' checks that apply to the project, in the order they run."""
    python = context.is_python
    scripts = context.scripts
    gens = _generators(context)
    locks = _locks(context)
    runtime = _runtime(context)
    lint = [
        *(
            [
                _command(
                    Family.LINT,
                    "fmt-ruff",
                    "Check that the Python is formatted",
                    *_uv("ruff", "format", "--check", "."),
                    fix="fmt-ruff",
                    files=PYTHON_FILES,
                ),
            ]
            if python
            else []
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "fmt-dprint",
                    "Check that the JSON, TOML, YAML and Dockerfiles are formatted",
                    "dprint",
                    "check",
                    fix="fmt-dprint",
                    files=DPRINT_FILES,
                ),
            ]
            if context.has("dprint.json")
            else []
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "ruff",
                    "Lint the Python with ruff",
                    *_uv("ruff", "check", "."),
                    files=PYTHON_FILES,
                ),
            ]
            if python
            else []
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "eslint",
                    "Lint with ESLint",
                    "pnpm",
                    "lint",
                    fix="fmt-eslint",
                ),
            ]
            if "lint" in scripts
            else []
        ),
        _iglootools(
            Family.LINT,
            "shell",
            "Lint the tracked shell scripts with shellcheck",
            "shell",
            "lint",
            files=SHELL_FILES,
        ),
        *(
            [
                _iglootools(
                    Family.LINT,
                    "github-actions",
                    "Lint the workflows, Dependabot config and actions with arbitre",
                    "github-workflows",
                    "lint",
                    files=GITHUB_ACTIONS_FILES,
                ),
            ]
            if any(workflowlint.is_arbitre_file(Path(path)) for path in context.tracked)
            else []
        ),
        _command(
            Family.LINT,
            "markdown",
            "Lint the Markdown with rumdl",
            "rumdl",
            "check",
            ".",
            fix="fmt-rumdl",
            files=RUMDL_FILES,
        ),
        _iglootools(
            Family.LINT,
            "docs",
            "Check the Markdown against the documentation guidelines",
            "docs",
            "lint",
            files=Files((MARKDOWN,), context.settings.docs_lint_exclude),
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "types",
                    "Type-check the Python with ty",
                    *_uv("ty", "check"),
                    files=_ty_files(context),
                ),
            ]
            if python
            else []
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "typecheck",
                    "Type-check with the package.json typecheck script",
                    "pnpm",
                    "typecheck",
                ),
            ]
            if "typecheck" in scripts
            else []
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "boundaries",
                    "Check the module boundaries (import-linter, in pyproject.toml)",
                    *_uv("lint-imports"),
                ),
            ]
            if python and "importlinter" in context.tool
            else []
        ),
        *(
            [
                _command(
                    Family.LINT,
                    "dead-code",
                    "Check for unused code with deadcode",
                    *_uv("deadcode", *dead_code_paths(context)),
                    files=Files(
                        tuple(f"{path}/**/*.py" for path in dead_code_paths(context)),
                    ),
                ),
                _iglootools(
                    Family.LINT,
                    "python",
                    "Check the Python for what the coding guidelines ask and ruff"
                    " cannot",
                    "python",
                    "lint",
                    files=Files(("**/*.py",)),
                ),
            ]
            if python
            else []
        ),
        *(_lint_lock(*lock) for lock in locks),
        *(
            _iglootools(
                Family.LINT,
                name,
                f"Check that regenerating {what} changes nothing",
                *args,
                "--check",
                fix=name,
                files=files,
            )
            for name, what, args, files in gens
        ),
        *(
            [
                _iglootools(
                    Family.LINT,
                    "guideline-indexes",
                    "Check that every guideline is listed in its directory's index",
                    "common",
                    "check-indexes",
                    files=Files(("guidelines/**",)),
                ),
            ]
            if context.is_common
            else []
        ),
        *(
            [
                _command(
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
                _command(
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
        _iglootools(
            Family.LINT,
            "setup",
            "Check the project's files against the project-setup guidelines",
            "repo",
            "lint-setup",
            files=Files(SETUP_FILES),
        ),
        *(
            []
            if context.is_common
            else [
                _iglootools(
                    Family.LINT,
                    "common-pins",
                    "Check that the pins on iglootools/common agree",
                    "repo",
                    "lint-common-pins",
                ),
            ]
        ),
        _iglootools(
            Family.LINT,
            "commits",
            "Check the branch's commit messages against the git guidelines",
            "repo",
            "lint-commits",
            needs=(requirements.GIT,),
        ),
    ]
    fmt = [
        *(
            [
                # Sorting imports is a lint rule (I001) to ruff, not formatting, so
                # `ruff format` alone leaves it for lint-ruff to report.
                _command(
                    Family.FMT,
                    "ruff-imports",
                    "Sort the Python imports with ruff",
                    *_uv("ruff", "check", "--select", "I", "--fix", "."),
                    files=PYTHON_FILES,
                ),
                _command(
                    Family.FMT,
                    "ruff",
                    "Format the Python with ruff",
                    *_uv("ruff", "format", "."),
                    files=PYTHON_FILES,
                ),
            ]
            if python
            else []
        ),
        *(
            [
                _command(
                    Family.FMT,
                    "eslint",
                    "Fix what ESLint can",
                    "pnpm",
                    "lint",
                    "--fix",
                ),
            ]
            if "lint" in scripts
            else []
        ),
        *(
            [
                _command(
                    Family.FMT,
                    "dprint",
                    "Format the JSON, TOML, YAML and Dockerfiles with dprint",
                    "dprint",
                    "fmt",
                    files=DPRINT_FILES,
                ),
            ]
            if context.has("dprint.json")
            else []
        ),
        _command(
            Family.FMT,
            "rumdl",
            "Format the Markdown with rumdl",
            "rumdl",
            "fmt",
            ".",
            files=RUMDL_FILES,
        ),
    ]
    gen = [
        _iglootools(Family.GEN, name, f"Regenerate {what}", *args, files=files)
        for name, what, args, files in gens
    ]
    lock = [
        _iglootools(
            Family.LOCK,
            name,
            f"Regenerate {lockfile} from {manifest}",
            "repo",
            f"lock-{name}",
            needs=LOCKING,
            files=Files((lockfile, manifest)),
        )
        for name, lockfile, manifest in locks
    ]
    test = [
        *(_suite(suite, runtime) for suite in suites(context)),
        *(
            [
                _command(
                    Family.TEST,
                    "pnpm",
                    "Run the package.json test script",
                    "pnpm",
                    "test",
                ),
            ]
            if "test" in scripts
            else []
        ),
    ]
    return [
        replace(check, rules=rules_of(check))
        for check in (*lint, *fmt, *gen, *lock, *test)
    ]


def own(context: Context) -> list[Check]:
    """Return the project's own mise tasks, as checks of the families they extend."""
    return [
        _own_check(key, task) for key, tasks in context.settings.tasks for task in tasks
    ]


def _own_check(key: str, task: str) -> Check:
    family = Family.TEST if key == "test-quick" else Family(key)
    return Check(
        family,
        task.removeprefix(f"{family}-"),
        f"Run the project's own mise task {task}",
        Kind.MISE_TASK,
        (task,),
        quick=key != "test",
        own=True,
    )


def available(context: Context) -> list[Check]:
    """Return every check of the project: iglootools', then the project's own."""
    return [*built_in(context), *own(context)]
