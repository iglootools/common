"""
Every rule of the project-setup guidelines, run over one project.

The rules themselves are in iglootools.projectsetup.rules (the tasks, the Python
settings, the repository files), iglootools.projectsetup.environment (installing,
running and shipping), iglootools.projectsetup.editor (VSCode) and
iglootools.projectsetup.toolconfig (each tool's own configuration); this applies the
ignore comments over all of them.
"""

from pathlib import Path

from iglootools import ignorecomments
from iglootools.projectsetup import editor, model, rules, toolconfig
from iglootools.projectsetup.environment import check_environment
from iglootools.projectsetup.model import (
    GITIGNORE,
    MISE_TOML,
    PYPROJECT,
    Project,
    SetupFinding,
    SetupRule,
)


def check_project(project: Project) -> list[SetupFinding]:
    """Return what *project* breaks, less the findings its comments silence."""
    findings = [
        *rules.check_tasks(project),
        *rules.check_python(project),
        *rules.check_gitignore(project),
        *rules.check_renovate(project),
        *rules.check_claude(project),
        *check_environment(project),
        *editor.check_editor(project),
        *toolconfig.check_tool_config(project),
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
