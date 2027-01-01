"""What a workflow and its jobs are called, and the comment saying what it does."""

from pathlib import Path

from iglootools.standards.githubworkflows.workflowfacts import Job, Workflow
from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)
from iglootools.standards.githubworkflows.workflowrules.reading import (
    check_commands,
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


def check_job_name(path: Path, job: Job) -> list[WorkflowFinding]:
    """
    Check that a job is named after the command it runs, `preflight` or `build`.

    Only when it runs one, as its last step. A job that goes on to an action, such as
    publishing what `iglootools repo python build` built, is named after that.
    """
    commands = [name for step in job.steps for name in check_commands(step)]
    last = check_commands(job.steps[-1]) if job.steps else []
    return (
        [
            WorkflowFinding(
                path,
                job.line,
                WorkflowRule.JOB_NAME,
                subject=job.id,
                expected=commands[0],
            ),
        ]
        if len(commands) == 1 and last == commands and commands[0] != job.id
        else []
    )
