from iglootools.project import output as project_output
from iglootools.project.run import RunReason, RunReasonKind


def test_a_missing_task_is_named() -> None:
    reason = RunReason(RunReasonKind.NO_SUCH_TASK, subject="lint")
    assert project_output.format_run_reason(reason) == "has no task 'lint'"
