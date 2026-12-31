"""
Move the modules of one area to their place in the layout by domain, as STEPS says.

    uv run --no-sync python tmp-refactoring/layout.py NAME

Each step moves modules and packages, extracts names from some, words the docstring of
each package it creates, removes the packages it empties, and tidies the imports.
"""

import ast
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from restructure import extract, module_path, move_modules

WIDTH = 88
MODULE = re.compile(r"iglootools\.\w+\.|tests/\w+/")


@dataclass(frozen=True)
class Part:
    """Names to extract: their module, the one they go to, and its docstring."""

    source: str
    target: str
    names: str
    doc: str = ""


@dataclass(frozen=True)
class Step:
    """
    What moves for one area.

    *moves* and *tests* have one `old new` pair per line, without the `iglootools.` and
    `tests.` they all start with; an empty line ends a batch, made before the next.
    *docs* are the docstrings of packages, by name; *emptied* the packages and modules
    it deletes; *aliases* the names imports give modules, renamed; and *replaced* what
    the rewriting leaves badly said: a file, its text, and the text instead.
    """

    moves: str = ""
    parts: tuple[Part, ...] = ()
    tests: str = ""
    docs: dict[str, str] = field(default_factory=dict[str, str])
    emptied: str = ""
    aliases: dict[str, str] = field(default_factory=dict[str, str])
    replaced: tuple[tuple[str, str, str], ...] = ()


STEPS = {
    "fix-option": Step(parts=(Part("build.cli", "build.cliwiring", "FIX_OPTION"),)),
    "foundation": Step(
        moves="""
distributions foundation.distributions
ignorecomments foundation.ignorecomments
jsonc foundation.jsonc
kebab foundation.kebab
parallel foundation.parallel
process foundation.process
rules foundation.rules
sizes foundation.sizes
versions foundation.versions
""",
        tests="""
test_distributions foundation.test_distributions
test_kebab foundation.test_kebab
test_parallel foundation.test_parallel
test_process foundation.test_process
test_rules foundation.test_rules
test_sizes foundation.test_sizes
test_versions foundation.test_versions
""",
        docs={
            "foundation": "What any domain may use: helpers and types that know none.",
        },
        replaced=(
            (
                "tests/foundation/test_rules.py",
                "Path(__file__).parent.parent",
                "Path(__file__).parents[2]",
            ),
        ),
    ),
    "tools": Step(
        moves="""
claude tools.claude
git tools.git
""",
        tests="""
claude tools.claude
git tools.git
""",
        docs={"tools": "The programs on this computer that the commands work through."},
    ),
    "workspace": Step(
        moves="""
checkout.clone workspace.clone
repo.cli.repository workspace.cliwiring.repository
workspace.cli.options workspace.cliwiring.options
workspace.cli.session workspace.cliwiring.session
""",
        tests="checkout.test_clone workspace.test_clone",
        docs={
            "workspace": (
                "The iglootools workspace: where it is, and each project's checkout."
            ),
            "workspace.cliwiring": (
                "What a command works on: one repository, or all the workspace's."
            ),
        },
        replaced=(
            (
                "pyproject.toml",
                'modules = ["iglootools.repo", "iglootools.workspace"]',
                'modules = ["iglootools.repo.cli", "iglootools.workspace.cli"]',
            ),
        ),
    ),
    "services": Step(
        moves="""
github.settings standards.github
github.output standards.github.output
github.cliwiring.settings standards.cli.settingsreview
github services.github
repo.cli.github_settings_cmd standards.cli.repo.github_settings_cmd
workspace.cli.github_settings_cmd standards.cli.workspace.github_settings_cmd
""",
        aliases={"settings_wiring": "settingsreview"},
        replaced=(
            (
                "tests/test_core_imports.py",
                """{"common", "github", "project", "workspace"}""",
                """{"common", "project", "services", "standards"}""",
            ),
            (
                "tests/test_core_imports.py",
                '.output" not in _core_modules("github")',
                '.output" not in _core_modules("standards")',
            ),
        ),
        tests="""
github.test_settings standards.github.test_settings
github.test_output standards.github.test_output
github services.github
""",
        docs={
            "services": "The services on the network that the commands work with.",
            "services.github": "Work with GitHub: its client, repositories and files.",
            "standards": "What a project is held to, by the guidelines and the checks.",
        },
    ),
    "pins": Step(
        moves="""
pins pins_held

pins_held pins.references

repo.cli.lint_common_pins_cmd pins.cli.repo.lint_common_pins_cmd
workspace.cli.lint_common_pins_cmd pins.cli.workspace.lint_common_pins_cmd
""",
        parts=(
            Part(
                "pins.references",
                "pins.commonreleases",
                "COMMON latest_release _tagged_version tag_commit",
                "The releases of iglootools/common, as GitHub lists them.",
            ),
        ),
        tests="test_pins pins.test_pins",
        docs={
            "pins": "Which release of iglootools/common a project is on.",
        },
        replaced=(
            (
                "src/iglootools/pins/references.py",
                """teach pins.rewrite its"
            " spelling\"""",
                """teach"
            " pins.references.rewrite its spelling\"""",
            ),
            (
                "src/iglootools/adoption/cliwiring.py",
                "commonreleases.COMMON.slug}: {newest}.",
                """commonreleases.COMMON.slug}:"
                f" {newest}.""",
            ),
        ),
    ),
    "project": Step(
        moves="""
build.cli project.cli.repo.run_cmd
build.cliwiring project.cliwiring
build.locks project.locks
build.owncommands project.owncommands
build.tasks project.tasks
clean project.clean
demo project.demo
mise.cli project.cli.mise
mise.lockcheck project.lockcheck
mise.taskblock project.taskblock
python.cli project.python.cli
python.codelint standards.python.codelint
python.declaredimports standards.python.declaredimports
python.devversion project.python.devversion
python.environment project.python.environment
python.ruletable standards.python.ruletable
python.verifyversion project.python.verifyversion
repo.cli.lock_cmd project.cli.repo.lock_cmd
workspace.cli.run_cmd project.cli.workspace.run_cmd
workspace.run project.run
""",
        parts=(
            Part(
                "project.python.cli",
                "standards.python.cli",
                "lint_code format_code_finding _CODE_MESSAGES",
                "The `iglootools python lint` command.",
            ),
            Part("pins.references", "project.locks", "locks_iglootools"),
            Part(
                "workspace.output",
                "project.output",
                "format_run_reason",
                "Word how a command ended in each project, for the CLI to print.",
            ),
        ),
        tests="""
build.test_locks project.test_locks
build.test_owncommands project.test_owncommands
build.test_tasks project.test_tasks
clean project.clean
demo project.demo
mise.test_lockcheck project.test_lockcheck
python.test_codelint standards.python.test_codelint
python.test_declaredimports standards.python.test_declaredimports
python.test_devversion project.python.test_devversion
python.test_environment project.python.test_environment
python.test_verifyversion project.python.test_verifyversion
test_project project.test_metadata
test_projectsettings project.test_settings
workspace.test_output project.test_output
workspace.test_run project.test_run
""",
        docs={
            "project.python": "Build a Python project managed with uv.",
            "standards.python": "Check a Python project's code against the guidelines.",
        },
        emptied="""
src/iglootools/build src/iglootools/mise src/iglootools/python
tests/build tests/mise tests/python
""",
        aliases={"build_cli": "run_cmd", "build_wiring": "project_wiring"},
        replaced=(
            (
                "src/iglootools/cli/python.py",
                "from iglootools.standards.python import cli",
                "from iglootools.standards.python import cli as lint_cli",
            ),
            ("src/iglootools/cli/python.py", "(cli.lint_code", "(lint_cli.lint_code"),
        ),
    ),
    "pullrequests": Step(
        moves="""
dependencies.cliwiring pullrequests.cli.renovating
dependencies pullrequests.dependencies
repo.cli.merge_when_green_cmd pullrequests.cli.repo.merge_when_green_cmd
repo.cli.pullrequest pullrequests.cli.pullrequest
repo.cli.renovate_cmd pullrequests.cli.repo.renovate_cmd
repo.cli.renovate_dry_run_cmd pullrequests.cli.repo.renovate_dry_run_cmd
repo.cli.ship_cmd pullrequests.cli.repo.ship_cmd
repo.cli.watch_ci_cmd pullrequests.cli.repo.watch_ci_cmd
workspace.cli.renovate_cmd pullrequests.cli.workspace.renovate_cmd
""",
        tests="""
dependencies pullrequests.dependencies
repo.test_cli pullrequests.test_cli
""",
        emptied="tests/repo",
    ),
    "checkouts": Step(
        moves="""
checkout checkouts

adoption.fromrelease checkouts.fromrelease
checkouts.cliwiring.options checkouts.cli.options
checkouts.cliwiring.statustable checkouts.cli.statustable
checkouts.cliwiring.syncreport checkouts.cli.syncreport
repo.cli.prune_branches_cmd checkouts.cli.repo.prune_branches_cmd
repo.cli.status_cmd checkouts.cli.repo.status_cmd
repo.cli.sync_cmd checkouts.cli.repo.sync_cmd
workspace.cli.clone_cmd checkouts.cli.workspace.clone_cmd
workspace.cli.init_cmd checkouts.cli.workspace.init_cmd
workspace.cli.prune_branches_cmd checkouts.cli.workspace.prune_branches_cmd
workspace.cli.setup checkouts.cliwiring.setup
workspace.cli.status_cmd checkouts.cli.workspace.status_cmd
workspace.cli.sync_cmd checkouts.cli.workspace.sync_cmd
workspace.setup checkouts.setup
workspace.setupfiles checkouts.setupfiles
workspace.toolchain checkouts.toolchain
""",
        parts=(
            Part(
                "adoption.cliwiring",
                "checkouts.cli.adoptrelease",
                "adopt_from_release",
                "Adopt a release of common before a sync, with that release's code.",
            ),
            Part(
                "workspace.output",
                "checkouts.output",
                "format_setup_step format_setup_problem _format_toolchain_error",
            ),
        ),
        tests="""
checkout checkouts

adoption.test_fromrelease checkouts.test_fromrelease
checkouts.test_cliwiring checkouts.test_reports
workspace.test_cli checkouts.test_cli
workspace.test_toolchain checkouts.test_toolchain
""",
        docs={
            "checkouts": (
                "The checkouts of the workspace: set up, cloned, synced and pruned."
            ),
            "checkouts.cliwiring": "What other domains' commands use of this one's.",
        },
        aliases={"checkout_output": "checkouts_output"},
        emptied="src/iglootools/workspace/output.py",
    ),
    "standards": Step(
        moves="""
checks.cli.checks_cmd standards.cli.repo.checks_cmd
checks.cli.family_cmds standards.cli.repo.family_cmds
checks.cli.mise_tasks_cmd standards.cli.repo.mise_tasks_cmd
checks.cli.preflight_quick_cmd standards.cli.repo.preflight_quick_cmd
checks.cli.running standards.cli.running
checks.cliwiring standards.cli.coverage
checks standards.checks
docs standards.docs
githubworkflows standards.workflows
projectsetup.cliwiring standards.cli.setupcheck
projectsetup standards.setup
repo.cli.lint_commits_cmd standards.cli.repo.lint_commits_cmd
repo.cli.lint_setup_cmd standards.cli.repo.lint_setup_cmd
shell standards.shell
workspace.cli.checks_cmd standards.cli.workspace.checks_cmd
workspace.cli.lint_setup_cmd standards.cli.workspace.lint_setup_cmd
""",
        tests="""
checks standards.checks
docs standards.docs
githubworkflows standards.workflows
projectsetup standards.setup
shell standards.shell
""",
        emptied="src/iglootools/standards/checks/cli",
        aliases={
            "checks_cli": "family_cmds",
            "checks_wiring": "coverage_cli",
            "githubworkflows_cli": "workflows_cli",
            "setup_wiring": "setupcheck",
        },
        replaced=(
            (
                "src/iglootools/standards/checks/registry/lint.py",
                "(projectsetup.rules)",
                "(standards.setup.rules)",
            ),
            (
                "tests/standards/setup/test_toolconfig.py",
                "Path(__file__).parents[2]",
                "Path(__file__).parents[3]",
            ),
            (
                "tests/standards/workflows/test_workflowrules.py",
                "Path(__file__).parents[2]",
                "Path(__file__).parents[3]",
            ),
        ),
    ),
    "adoption": Step(
        moves="""
adoption.cliwiring adoption.cli.adopting
repo.cli.adopt_common_cmd adoption.cli.repo.adopt_common_cmd
workspace.cli.adopt_common_cmd adoption.cli.workspace.adopt_common_cmd
workspace.cli.adoptboard adoption.cli.adoptboard
""",
        emptied="src/iglootools/repo src/iglootools/workspace/cli",
        aliases={"adoption_wiring": "adopting"},
        replaced=(
            (
                "pyproject.toml",
                'modules = ["iglootools.repo.cli", "iglootools.workspace.cli"]',
                'modules = ["iglootools.**.cli.repo", "iglootools.**.cli.workspace"]',
            ),
        ),
    ),
}


def main(name: str) -> None:
    """Make the step called *name*."""
    step = STEPS[name]
    _move("iglootools", step.moves)
    for part in step.parts:
        extract(
            f"iglootools.{part.source}",
            f"iglootools.{part.target}",
            part.doc,
            frozenset(part.names.split()),
        )
    _move("tests", step.tests)
    for package, doc in step.docs.items():
        init = module_path(f"iglootools.{package}")
        init.write_text(f'"""{doc}"""\n', encoding="utf-8")
    for package in step.emptied.split():
        path = Path(package)
        left = [
            f
            for f in ([path] if path.suffix else path.rglob("*.py"))
            if any(
                isinstance(node, ast.FunctionDef | ast.ClassDef | ast.Assign)
                for node in ast.parse(f.read_text(encoding="utf-8")).body
            )
        ]
        if left:
            said = f"{package} still holds {left}"
            raise SystemExit(said)
        subprocess.run(["git", "rm", "-rqf", package], check=True)
    _rename_aliases(step.aliases)
    for file, old, new in step.replaced:
        found = Path(file).read_text(encoding="utf-8")
        if old not in found:
            said = f"{old!r} is not in {file}"
            raise SystemExit(said)
        Path(file).write_text(found.replace(old, new), encoding="utf-8")
    fix = ["ruff", "check", "--quiet", "--fix", "--select", "F401,I001,COM812"]
    form = ["ruff", "format", "--quiet"]
    # Twice: formatting wraps lines, which then lack their trailing comma.
    for command in (fix, form, fix, form):
        subprocess.run([*command, "src", "tests"], check=True)
    for path in _python_files():
        _wrap_prose(path)
    subprocess.run(["rumdl", "fmt", "--quiet", "."], check=True)


def _python_files() -> list[Path]:
    return [path for root in ("src", "tests") for path in Path(root).rglob("*.py")]


def _rename_aliases(aliases: dict[str, str]) -> None:
    for path in _python_files() if aliases else []:
        text = path.read_text(encoding="utf-8")
        for old, new in aliases.items():
            text = re.sub(rf"(?<![\w.]){old}(?!\w)", new, text)
            text = text.replace(f"import {new} as {new}", f"import {new}")
            text = text.replace(f", {new} as {new}", f", {new}")
        path.write_text(text, encoding="utf-8")


def _wrap_prose(path: Path) -> None:
    """Wrap again each paragraph where a module's new name made a line too long."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    prose = _prose_lines(text)
    long = next(
        (n for n in sorted(prose) if len(lines[n]) > WIDTH and MODULE.search(lines[n])),
        None,
    )
    if long is None:
        return
    found = re.match(r"\s*(?:# )?", lines[long])
    prefix = found[0] if found else ""

    def belongs(n: int) -> bool:
        said = lines[n].removeprefix(prefix) if n in prose else ""
        return lines[n].startswith(prefix) and bool(said) and not said[0].isspace()

    first, last = long, long
    while belongs(first - 1):
        first -= 1
    while belongs(last + 1):
        last += 1
    said = " ".join(line.removeprefix(prefix) for line in lines[first : last + 1])
    lines[first : last + 1] = textwrap.wrap(
        said,
        WIDTH,
        initial_indent=prefix,
        subsequent_indent=prefix,
        break_long_words=False,
        break_on_hyphens=False,
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _wrap_prose(path)


def _prose_lines(text: str) -> set[int]:
    """Return the lines, from 0, of the comments and inside the docstrings."""
    return {
        line
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for line in range(node.lineno, (node.end_lineno or 0) - 1)
    } | {n for n, line in enumerate(text.splitlines()) if re.match(r"\s*# ", line)}


def _move(root: str, pairs: str) -> None:
    for batch in filter(None, pairs.strip().split("\n\n")):
        names = [line.split() for line in batch.splitlines()]
        move_modules({f"{root}.{old}": f"{root}.{new}" for old, new in names})


if __name__ == "__main__":
    main(sys.argv[1])
