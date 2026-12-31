"""
Word the workspace commands' results: the sentences the core leaves out.

The core returns kinds and fields; each function here returns the unindented text a
user reads for one of them, and the command indents and marks it.
"""

from iglootools.services.github.client import GitHubError
from iglootools.workspace.run import RunReason, RunReasonKind
from iglootools.workspace.setup import (
    SetupFailure,
    SetupProblem,
    SetupStep,
    SetupStepKind,
)
from iglootools.workspace.toolchain import ToolchainError, ToolchainErrorKind


def format_run_reason(reason: RunReason) -> str:
    """Return why a command was skipped or failed in a repository."""
    match reason.kind:
        case RunReasonKind.NOT_CLONED:
            return "not cloned"
        case RunReasonKind.NO_IGLOOTOOLS:
            return "does not lock iglootools"
        case RunReasonKind.NO_SUCH_TASK:
            return f"has no task {reason.subject!r}"
        case RunReasonKind.NO_SUCH_CHECK:
            return f"has no check {reason.subject!r}"
        case RunReasonKind.CHECKS_UNLISTED:
            return f"iglootools: {reason.error}"
        case RunReasonKind.TASKS_UNLISTED:
            return f"mise: {reason.error}"
        case RunReasonKind.EXITED:
            return f"exited {reason.exit_status}"


def format_setup_step(step: SetupStep, *, dry_run: bool) -> str:
    """Return what setting the workspace up did, or would do in a dry run."""
    match step.kind:
        case SetupStepKind.CREATE:
            return f"{'would create' if dry_run else 'created'} {step.name}/"
        case SetupStepKind.WRITE:
            return f"{'would write' if dry_run else 'wrote'} {step.name}"
        case SetupStepKind.INSTALL:
            verb = "would install" if dry_run else "installed"
            return f"{verb} iglootools {step.version} with uv"


def format_setup_problem(problem: SetupProblem) -> str:
    """Return what kept the workspace from being set up."""
    match problem:
        case SetupFailure():
            return f"`{' '.join(problem.command)}` failed: {problem.output}"
        case GitHubError():
            return problem.detail
        case ToolchainError():
            return _format_toolchain_error(problem)


def _format_toolchain_error(error: ToolchainError) -> str:
    match error.kind:
        case ToolchainErrorKind.NO_RELEASE:
            return "iglootools/common has no release for the workspace to use"
        case ToolchainErrorKind.NO_FILE:
            return f"iglootools/common {error.tag} has no {', '.join(error.missing)}"
        case ToolchainErrorKind.MISSING_PIN:
            return f"iglootools/common {error.tag} lacks {', '.join(error.missing)}"
