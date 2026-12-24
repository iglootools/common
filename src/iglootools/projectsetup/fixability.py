"""
Which setup rules `lint-setup --fix` can fix, and why it leaves the others.

Everything with one right result is fixed, and the rest is left to a person
(docs/architecture-decision-record.md › ADR-013). A test holds every rule to being in
one of the two tables below, so a new rule comes with that decision made.
"""

from enum import StrEnum

from iglootools.projectsetup.rules import SetupRule


class ManualReason(StrEnum):
    """Why a finding has no fix: what a person has to decide or do."""

    PROJECT_DESIGN = "project-design"
    """The right result depends on what the project does or how it is built."""
    WRITTEN_REASON = "written-reason"
    """The rule asks for an explanation, which only a person can give."""
    NEW_PIN = "new-pin"
    """Something has to be pinned: which release, tag or digest is looked up."""
    LOSES_CONTENT = "loses-content"
    """The fix deletes text, settings or files someone wrote."""
    GENERATED = "generated"
    """Another command writes it."""


MANUAL: dict[SetupRule, ManualReason] = {
    SetupRule.TASK_MISSING: ManualReason.GENERATED,
    SetupRule.TASK_UNREACHED: ManualReason.PROJECT_DESIGN,
    SetupRule.TASK_NAME: ManualReason.PROJECT_DESIGN,
    SetupRule.MULTI_LINE_TASK: ManualReason.PROJECT_DESIGN,
    SetupRule.BARE_TOOL: ManualReason.PROJECT_DESIGN,
    SetupRule.BUILD_CONSTRAINTS: ManualReason.NEW_PIN,
    SetupRule.BUILD_HASHES: ManualReason.GENERATED,
    SetupRule.IGNORE_IMPORTS_REASON: ManualReason.WRITTEN_REASON,
    SetupRule.INVALID_IGNORE: ManualReason.WRITTEN_REASON,
    SetupRule.INSTALL_TASKS: ManualReason.PROJECT_DESIGN,
    SetupRule.PYTEST_XDIST: ManualReason.PROJECT_DESIGN,
    SetupRule.FORMAT_TOOLS: ManualReason.NEW_PIN,
    SetupRule.VERSIONING: ManualReason.PROJECT_DESIGN,
    SetupRule.GIT_ENVIRONMENT: ManualReason.PROJECT_DESIGN,
    SetupRule.COMMUNITY_FILE: ManualReason.LOSES_CONTENT,
    SetupRule.IGLOOTOOLS_PIN: ManualReason.NEW_PIN,
    SetupRule.DEVCONTAINER_SETTINGS: ManualReason.LOSES_CONTENT,
    SetupRule.PATCHING_FIXTURE: ManualReason.PROJECT_DESIGN,
    SetupRule.RELEASE_AGE_EXCEPTION: ManualReason.LOSES_CONTENT,
    SetupRule.IMAGE_DIGEST: ManualReason.NEW_PIN,
}
"""Each rule no fix covers, with why."""

FIXED: dict[SetupRule, ManualReason | None] = {
    SetupRule.PYTHON_VERSION: ManualReason.PROJECT_DESIGN,
    SetupRule.TY_CONFIG: ManualReason.PROJECT_DESIGN,
    SetupRule.PATCHING_BAN: None,
    SetupRule.GITIGNORE_ENTRY: None,
    SetupRule.UV_INTERPRETER: None,
    SetupRule.DEPS_UV: ManualReason.LOSES_CONTENT,
    SetupRule.PACKAGING: ManualReason.PROJECT_DESIGN,
    SetupRule.DEMO_CAST: ManualReason.LOSES_CONTENT,
    SetupRule.RUFF_CONFIG: None,
    SetupRule.PYTEST_OPEN_RESOURCES: None,
    SetupRule.BOUNDARIES_CONFIG: ManualReason.PROJECT_DESIGN,
    SetupRule.RUMDL_CONFIG: None,
    SetupRule.MISE_LOCKFILE: None,
    SetupRule.RELEASE_AGE: None,
    SetupRule.FILE_TASK: None,
    SetupRule.RENOVATE_TOOL: ManualReason.NEW_PIN,
    SetupRule.RENOVATE_PRESET: ManualReason.PROJECT_DESIGN,
    SetupRule.CLAUDE_PLUGIN: ManualReason.PROJECT_DESIGN,
    SetupRule.DEPENDABOT_UV: ManualReason.PROJECT_DESIGN,
    SetupRule.DEPENDABOT_VERSION_UPDATES: None,
    SetupRule.FORMATTER_RECOMMENDED: None,
    SetupRule.EXTENSION_RECOMMENDED: None,
    SetupRule.FORMAT_ON_SAVE: None,
    SetupRule.TY_EXTENSION: None,
    SetupRule.MISE_WRITES_SETTINGS: None,
    SetupRule.DEVCONTAINER_EXTENSIONS: ManualReason.PROJECT_DESIGN,
    SetupRule.DPRINT_CONFIG: ManualReason.NEW_PIN,
}
"""Each rule a fix covers, with why it leaves some of its findings, if it does."""


def reason_left(rule: SetupRule) -> ManualReason | None:
    """Return why a finding of *rule* was not fixed, None when a fix should have."""
    return MANUAL.get(rule) or FIXED.get(rule)
