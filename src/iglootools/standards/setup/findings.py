"""The setup rules by name, and what one finds."""

from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.standards.setup.fixes import Fix


class SetupRule(StrEnum):
    """A rule of the project-setup guidelines a project breaks."""

    MULTI_LINE_TASK = auto()
    BARE_TOOL = auto()
    PYTHON_VERSION = auto()
    BUILD_CONSTRAINTS = auto()
    BUILD_HASHES = auto()
    TY_CONFIG = auto()
    PATCHING_BAN = auto()
    IGNORE_IMPORTS_REASON = auto()
    GITIGNORE_ENTRY = auto()
    RENOVATE_PRESET = auto()
    CLAUDE_PLUGIN = auto()
    INVALID_IGNORE = auto()
    UV_INTERPRETER = auto()
    DEPS_UV = auto()
    INSTALL_TASKS = auto()
    PYTEST_XDIST = auto()
    PYTEST_OPEN_RESOURCES = auto()
    FORMAT_TOOLS = auto()
    VERSIONING = auto()
    PACKAGING = auto()
    GIT_ENVIRONMENT = auto()
    COMMUNITY_FILE = auto()
    DEMO_CAST = auto()
    IGLOOTOOLS_PIN = auto()
    DEPENDABOT_UV = auto()
    DEPENDABOT_VERSION_UPDATES = auto()
    FORMATTER_RECOMMENDED = auto()
    DEVCONTAINER_EXTENSIONS = auto()
    DEVCONTAINER_SETTINGS = auto()
    MISE_WRITES_SETTINGS = auto()
    RUFF_CONFIG = auto()
    PATCHING_FIXTURE = auto()
    BOUNDARIES_CONFIG = auto()
    DPRINT_CONFIG = auto()
    RUMDL_CONFIG = auto()
    MISE_LOCKFILE = auto()
    RELEASE_AGE = auto()
    RELEASE_AGE_EXCEPTION = auto()
    IMAGE_DIGEST = auto()
    FILE_TASK = auto()
    RENOVATE_TOOL = auto()
    EXTENSION_RECOMMENDED = auto()
    FORMAT_ON_SAVE = auto()
    TY_EXTENSION = auto()


@dataclass(frozen=True)
class SetupFinding:
    """
    A broken rule, at a line of a file (1-based) relative to the project's root.

    *subject* is what the rule found (a task, a setting, an entry), and *expected*
    what it should be, when the rule knows. *fix* is the change to *path* that ends it,
    when there is one right result.
    """

    path: Path
    line: int
    rule: SetupRule
    subject: str
    expected: str | None = None
    fix: Fix | None = None
