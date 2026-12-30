"""What several rules read of a workflow: its actions, calls and tasks."""

import re

from iglootools.githubworkflows.workflowfacts import Job, Step, Workflow

_CI_TASK = re.compile(r"\bmise run (ci-[\w-]+)")


def report_line(workflow: Workflow) -> int:
    """Return the line a finding about the whole workflow is at: `name:`, or 1."""
    return workflow.name_line or 1


def action(step: Step) -> str | None:
    """Return the action *step* uses, without its version, None for a `run:` step."""
    return step.uses.split("@")[0] if step.uses is not None else None


def called_workflow(job: Job) -> str:
    """Return the workflow *job* calls, without its version, empty when it has steps."""
    return (job.calls or "").split("@")[0]


def job_lines(workflow: Workflow, job: Job) -> list[str]:
    """Return the lines of *job*, from its id to the next job's or the file's end."""
    later = sorted(other.line for other in workflow.jobs if other.line > job.line)
    end = later[0] - 1 if later else len(workflow.lines)
    return list(workflow.lines[job.line - 1 : end])


def ci_tasks(job: Job) -> list[str]:
    """Return the `ci-*` tasks the job's `run:` steps start, in order, once each."""
    return list(
        dict.fromkeys(
            task
            for step in job.steps
            for line in step.script
            for task in _CI_TASK.findall(line)
        ),
    )


def last_task(step: Step) -> str | None:
    """Return the last `ci-*` task *step* runs, None when it runs none."""
    tasks = [str(task) for line in step.script for task in _CI_TASK.findall(line)]
    return tasks[-1] if step.uses is None and tasks else None
