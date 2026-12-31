"""What the repository ignores, and its Claude Code settings (repository.md)."""

from collections.abc import Mapping
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddLine, EnablePlugins
from iglootools.standards.setup.model import (
    CLAUDE_SETTINGS,
    GITIGNORE,
    VSCODE_SETTINGS,
    Project,
)
from iglootools.tools.claude.plugin import PROJECT_PLUGINS, RETIRED_PLUGINS

GITIGNORE_ENTRIES = (
    ".DS_Store",
    ".iglootools/",
    ".claude/worktrees/",
    ".claude/settings.local.json",
    "mise.local.toml",
)
"""What every committed `.gitignore` lists (repository.md)."""


MISE_TOOLS_ENTRY = ".vscode/mise-tools/"
"""What a project committing `.vscode/settings.json` ignores too (ide.md)."""


VENV_ENTRY = ".venv/"
"""What a project with a `uv.lock` ignores too (iglootools-cli.md)."""


BYTECODE_ENTRY = "__pycache__/"
"""What a Python project ignores too (repository.md)."""


def check_gitignore(project: Project) -> list[SetupFinding]:
    """
    Check that the committed `.gitignore` lists what every project ignores.

    And `.vscode/mise-tools/` where `.vscode/settings.json` is committed, `.venv/`
    where there is a `uv.lock`, and `__pycache__/` in a Python project.
    """
    entries = {line.strip().strip("/") for line in project.gitignore or ()}
    wanted = (
        *GITIGNORE_ENTRIES,
        *([MISE_TOOLS_ENTRY] if VSCODE_SETTINGS.as_posix() in project.tracked else []),
        *([VENV_ENTRY] if project.has_uv_lock else []),
        *([BYTECODE_ENTRY] if project.is_python else []),
    )
    return [
        SetupFinding(
            GITIGNORE,
            1,
            SetupRule.GITIGNORE_ENTRY,
            entry,
            fix=AddLine(entry),
        )
        for entry in wanted
        if entry.strip("/") not in entries
    ]


def check_claude(project: Project) -> list[SetupFinding]:
    """
    Check that `.claude/settings.json` is committed and enables the project plugins.

    Every project that contains or manages Python code enables each of PROJECT_PLUGINS
    (claude-code.md), and no project enables one of RETIRED_PLUGINS.
    """
    plugins = cast(
        "Mapping[str, object]",
        (project.claude_settings or {}).get("enabledPlugins", {}),
    )
    fix = EnablePlugins(PROJECT_PLUGINS if project.manages_python else ())
    return [
        *(
            [
                SetupFinding(
                    CLAUDE_SETTINGS,
                    1,
                    SetupRule.CLAUDE_PLUGIN,
                    "is untracked: commit it, so everyone who clones gets the plugins",
                ),
            ]
            if project.claude_settings is not None
            and not project.claude_settings_tracked
            else []
        ),
        *(
            SetupFinding(
                CLAUDE_SETTINGS,
                1,
                SetupRule.CLAUDE_PLUGIN,
                f"does not enable {name}: run `claude plugin install {name} --scope"
                " project`, or let `iglootools repo adopt-common` add it",
                fix=fix,
            )
            for name in PROJECT_PLUGINS
            if project.manages_python and plugins.get(name) is not True
        ),
        *(
            SetupFinding(
                CLAUDE_SETTINGS,
                1,
                SetupRule.CLAUDE_PLUGIN,
                f"enables {name}, which {', '.join(PROJECT_PLUGINS)} replaces: remove"
                " it, or let `iglootools repo adopt-common` do so",
                fix=fix,
            )
            for name in RETIRED_PLUGINS
            if plugins.get(name) is True
        ),
    ]
