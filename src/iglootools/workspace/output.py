"""Word how a command ended in each project, for the CLI modules."""

from iglootools.workspace.run import RunReason, RunReasonKind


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
        case RunReasonKind.NO_DEMO:
            return "records no demo"
        case RunReasonKind.CHECKS_UNLISTED:
            return f"iglootools: {reason.error}"
        case RunReasonKind.TASKS_UNLISTED:
            return f"mise: {reason.error}"
        case RunReasonKind.EXITED:
            return f"exited {reason.exit_status}"
