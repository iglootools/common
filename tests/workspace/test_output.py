from iglootools.workspace.output import format_run_reason
from iglootools.workspace.run import RunReason, RunReasonKind


def test_a_missing_task_is_named() -> None:
    reason = RunReason(RunReasonKind.NO_SUCH_TASK, subject="lint")
    assert format_run_reason(reason) == "has no task 'lint'"
