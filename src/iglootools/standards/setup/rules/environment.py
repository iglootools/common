"""
The rules about how a project runs its tools, and what it keeps out or pins.

The formatters it installs (formatting.md), the git variables a test suite clears, the
files it keeps out of its repository (repository.md, cli-demo.md) and the pin on the
iglootools command (iglootools-cli.md). check_environment also runs uv's rules, the
Python package's and Dependabot's.
"""

from pathlib import Path

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import (
    AddLine,
)
from iglootools.standards.setup.lookup import pyproject_line
from iglootools.standards.setup.model import (
    GITIGNORE,
    MISE_TOML,
    PYPROJECT,
    Project,
    table,
)
from iglootools.standards.setup.rules.dependabot import check_dependabot
from iglootools.standards.setup.rules.pythonpackage import (
    check_python_package,
    dev_dependencies,
)
from iglootools.standards.setup.rules.uvsetup import check_uv

FORMATTERS = ("dprint", "rumdl")
"""The formatters every project pins in `[tools]` (formatting.md)."""

IGLOOTOOLS_PIN = "iglootools @ git+https://github.com/iglootools/common@v"
COMMUNITY_FILES = ("CODE_OF_CONDUCT.md", "SECURITY.md")
"""The files the organization's `.github` repository holds for every repository."""

ORGANIZATION_REPOSITORY = ".github"
DEMO_OUTPUTS = ("demo/demo.cast", "demo/demo.gif")
GIT_VARIABLES_HOOK = "--local-env-vars"


def check_environment(project: Project) -> list[SetupFinding]:
    """Check how the project installs and runs its tools, and what it ships."""
    return [
        *(check_uv(project) if project.has_uv_lock else []),
        *check_format_tools(project),
        *(check_python_package(project) if project.is_python else []),
        *check_git_environment(project),
        *check_community_files(project),
        *check_demo_cast(project),
        *check_iglootools_pin(project),
        *check_dependabot(project),
    ]


def check_format_tools(project: Project) -> list[SetupFinding]:
    """Check that dprint and rumdl are pinned in `[tools]`."""
    tools = table(project.mise, "tools")
    return [
        SetupFinding(MISE_TOML, 1, SetupRule.FORMAT_TOOLS, tool)
        for tool in FORMATTERS
        if tool not in tools
    ]


def check_git_environment(project: Project) -> list[SetupFinding]:
    """Check that a suite whose code runs git clears git's variables first."""
    clears = GIT_VARIABLES_HOOK in (project.conftest or "")
    return (
        [
            SetupFinding(
                Path("tests/conftest.py"),
                1,
                SetupRule.GIT_ENVIRONMENT,
                "pytest_configure",
            ),
        ]
        if project.runs_git and "tests" in project.directories and not clears
        else []
    )


def check_community_files(project: Project) -> list[SetupFinding]:
    """Check that the project keeps no code of conduct or security policy of its own."""
    if project.name == ORGANIZATION_REPOSITORY:
        return []
    return [
        SetupFinding(Path(path), 1, SetupRule.COMMUNITY_FILE, path)
        for path in sorted(project.tracked)
        if Path(path).name in COMMUNITY_FILES
    ]


def check_demo_cast(project: Project) -> list[SetupFinding]:
    """Check that no recording is tracked, and that a demo's are ignored."""
    tracked = [
        SetupFinding(Path(path), 1, SetupRule.DEMO_CAST, path)
        for path in sorted(project.tracked)
        if path.endswith(".cast") or path in DEMO_OUTPUTS
    ]
    ignored = {line.strip().lstrip("/") for line in project.gitignore or ()}
    unignored = [
        SetupFinding(
            GITIGNORE,
            1,
            SetupRule.DEMO_CAST,
            output,
            expected="ignored",
            fix=AddLine(output),
        )
        for output in DEMO_OUTPUTS
        if "demo" in project.directories and output not in ignored
    ]
    return [*tracked, *unignored]


def check_iglootools_pin(project: Project) -> list[SetupFinding]:
    """Check that the iglootools command is a dev dependency pinned to a release."""
    if project.is_common:
        return []
    pinned = any(
        entry.startswith(IGLOOTOOLS_PIN) for entry in dev_dependencies(project)
    )
    return (
        []
        if pinned
        else [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "dev"),
                SetupRule.IGLOOTOOLS_PIN,
                "iglootools",
                expected=f"{IGLOOTOOLS_PIN}<version>",
            ),
        ]
    )
