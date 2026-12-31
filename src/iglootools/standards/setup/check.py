"""
Every rule of the project-setup guidelines, run over one project.

Each rule is in iglootools.standards.setup.rules, by subject; this applies the ignore
comments over all of them. A finding in a file with `#` comments is silenced as a
workflow's is (iglootools.foundation.ignorecomments), by a comment naming the rule and
the reason:

    run = "ruff check ."  # iglootools: ignore=bare-tool <reason>
"""

from pathlib import Path

from iglootools.foundation import ignorecomments
from iglootools.standards.setup import model
from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.model import GITIGNORE, MISE_TOML, PYPROJECT, Project
from iglootools.standards.setup.rules import editor
from iglootools.standards.setup.rules.editor import check_editor
from iglootools.standards.setup.rules.environment import check_environment
from iglootools.standards.setup.rules.formatting import check_dprint, check_rumdl
from iglootools.standards.setup.rules.importlinter import (
    check_boundaries,
    check_ignore_imports,
)
from iglootools.standards.setup.rules.pinning import (
    check_image_digests,
    check_mise_lockfile,
    check_release_age,
)
from iglootools.standards.setup.rules.pytestsettings import (
    check_open_resources,
    check_patching_fixture,
    check_pytest_addopts,
)
from iglootools.standards.setup.rules.pythonbuild import (
    check_build_constraints,
    check_build_hashes,
    check_python_version,
    check_ty,
)
from iglootools.standards.setup.rules.renovate import (
    check_renovate,
    check_renovate_tool,
)
from iglootools.standards.setup.rules.repository import check_claude, check_gitignore
from iglootools.standards.setup.rules.ruff import check_patching_ban, check_ruff
from iglootools.standards.setup.rules.tasks import check_file_tasks, check_task_bodies


def check_project(project: Project) -> list[SetupFinding]:
    """Return what *project* breaks, less the findings its comments silence."""
    findings = [
        *check_task_bodies(project),
        *check_python(project),
        *check_gitignore(project),
        *check_renovate(project),
        *check_claude(project),
        *check_environment(project),
        *check_editor(project),
        *check_tool_config(project),
    ]
    known = set(SetupRule)
    commented = {
        MISE_TOML: project.mise_lines,
        PYPROJECT: project.pyproject_lines,
        GITIGNORE: project.gitignore or (),
        editor.VSCODE_SETTINGS: project.vscode_settings_lines,
        editor.VSCODE_EXTENSIONS: project.vscode_extensions_lines,
        editor.DEVCONTAINER: project.devcontainer_lines,
        model.DPRINT: project.dprint_lines,
        model.RUMDL: project.rumdl_lines,
        model.PNPM_WORKSPACE: project.pnpm_workspace_lines,
        **{
            Path(path): tuple(text.splitlines())
            for path, text in project.dockerfiles.items()
        },
        **{
            model.MISE_TASKS / name.replace(":", "/"): tuple(text.splitlines())
            for name, text in project.file_tasks.items()
        },
        **{
            Path(path): tuple(text.splitlines())
            for path, text in project.conftests.items()
        },
    }
    ignores = {path: ignorecomments.find(lines) for path, lines in commented.items()}
    return [
        *(
            finding
            for finding in findings
            if not ignorecomments.silences(
                ignores.get(finding.path, []),
                finding.rule,
                finding.line,
                known,
            )
        ),
        *(
            SetupFinding(path, ignore.line, SetupRule.INVALID_IGNORE, ignore.rule)
            for path, found in ignores.items()
            for ignore in ignorecomments.invalid(found, known)
        ),
    ]


def check_python(project: Project) -> list[SetupFinding]:
    """Check the settings every Python project shares; nothing in any other."""
    if not project.is_python:
        return []
    return [
        *check_python_version(project),
        *check_build_constraints(project),
        *(check_build_hashes(project) if project.builds_package else []),
        *check_ty(project),
        *check_patching_ban(project),
        *check_ignore_imports(project),
    ]


def check_tool_config(project: Project) -> list[SetupFinding]:
    """Check how each tool is configured, where the project uses it."""
    return [
        *(
            [
                *check_ruff(project),
                *check_pytest_addopts(project),
                *check_open_resources(project),
                *check_patching_fixture(project),
                *check_boundaries(project),
            ]
            if project.is_python
            else []
        ),
        *check_dprint(project),
        *check_rumdl(project),
        *check_mise_lockfile(project),
        *check_release_age(project),
        *check_image_digests(project),
        *check_file_tasks(project),
        *check_renovate_tool(project),
    ]
