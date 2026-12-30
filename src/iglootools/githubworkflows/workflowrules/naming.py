"""What a workflow and its jobs are called, and the comment saying what it does."""

from pathlib import Path

from iglootools.githubworkflows.workflowfacts import Job, Workflow
from iglootools.githubworkflows.workflowrules.model import WorkflowFinding, WorkflowRule
from iglootools.githubworkflows.workflowrules.reading import (
    ci_tasks,
    last_task,
    report_line,
)


def check_name(workflow: Workflow) -> list[WorkflowFinding]:
    """Check that `name:` is the file's stem (workflows.md › Name every workflow)."""
    return (
        []
        if workflow.name == workflow.path.stem
        else [
            WorkflowFinding(
                workflow.path,
                report_line(workflow),
                WorkflowRule.WORKFLOW_NAME,
                subject=workflow.name or "",
                expected=workflow.path.stem,
            ),
        ]
    )


def check_description(workflow: Workflow) -> list[WorkflowFinding]:
    """Check that a comment saying what the workflow does follows `name:`."""
    after_name = workflow.lines[workflow.name_line or 0 :]
    first = next((line for line in after_name if line.strip()), "")
    return (
        []
        if first.startswith("#")
        else [
            WorkflowFinding(
                workflow.path,
                report_line(workflow),
                WorkflowRule.WORKFLOW_DESCRIPTION,
                subject=workflow.path.name,
            ),
        ]
    )


def check_job_tasks(path: Path, job: Job) -> list[WorkflowFinding]:
    """
    Check that a job runs one `ci-*` task, and is named after it.

    The name is checked only when the task is the job's last step. A job that goes on
    to an action, such as publishing what `ci-build` built, is named after that.
    """
    tasks = ci_tasks(job)
    last = job.steps[-1] if job.steps else None
    named_after = last_task(last) if last is not None else None
    return [
        *(
            [
                WorkflowFinding(
                    path,
                    job.line,
                    WorkflowRule.ONE_CI_TASK,
                    subject=job.id,
                    expected=", ".join(tasks),
                ),
            ]
            if len(tasks) > 1
            else []
        ),
        *(
            [
                WorkflowFinding(
                    path,
                    job.line,
                    WorkflowRule.JOB_NAME,
                    subject=job.id,
                    expected=named_after.removeprefix("ci-"),
                ),
            ]
            if named_after is not None and named_after.removeprefix("ci-") != job.id
            else []
        ),
    ]
