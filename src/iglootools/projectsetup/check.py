"""
Every rule of the project-setup guidelines, run over one project.

The rules themselves are in iglootools.projectsetup.rules (the tasks, the Python
settings, the repository files) and iglootools.projectsetup.environment (installing,
running and shipping); this applies the ignore comments over all of them.
"""

from iglootools import ignorecomments
from iglootools.projectsetup import editor, rules
from iglootools.projectsetup.environment import check_environment
from iglootools.projectsetup.rules import (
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
    ]
    known = set(SetupRule)
    commented = {
        MISE_TOML: project.mise_lines,
        PYPROJECT: project.pyproject_lines,
        GITIGNORE: project.gitignore or (),
        editor.VSCODE_SETTINGS: project.vscode_settings_lines,
        editor.DEVCONTAINER: project.devcontainer_lines,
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
