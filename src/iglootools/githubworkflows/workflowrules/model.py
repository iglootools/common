"""The rules on workflows, and what breaking one returns."""

from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path


class WorkflowRule(StrEnum):
    """A rule a workflow, or the list of workflows, breaks."""

    WORKFLOW_NAME = auto()
    WORKFLOW_DESCRIPTION = auto()
    WORKFLOW_UNLISTED = auto()
    LISTED_WORKFLOW_MISSING = auto()
    CI_SECTION_MISSING = auto()
    MANUAL_DISPATCH = auto()
    DISPATCH_HINT = auto()
    JOB_NAME = auto()
    ONE_CI_TASK = auto()
    MISE_VERSION_PIN = auto()
    MISE_INSTALL_ENV = auto()
    CONCURRENCY_MAIN = auto()
    REUSABLE_CONCURRENCY = auto()
    VERSION_INPUT = auto()
    UV_LOCKED = auto()
    RELEASE_QUEUE = auto()
    RELEASE_DRY_RUN = auto()
    TRUSTED_PUBLISHING = auto()
    RELEASE_CHECKOUT = auto()
    SHARED_WORKFLOW_TAG = auto()
    SHARED_WORKFLOW_USED = auto()
    DEPENDENCY_SUBMISSION = auto()
    PATH_FILTER = auto()
    INVALID_IGNORE = auto()


@dataclass(frozen=True)
class WorkflowFinding:
    """
    A broken rule, at a line of a file (1-based), with what it concerns.

    *subject* is what the rule found (the name, the job, the missing trigger, the file),
    and *expected* what it should be, when the rule knows.
    """

    path: Path
    line: int
    rule: WorkflowRule
    subject: str
    expected: str | None = None
