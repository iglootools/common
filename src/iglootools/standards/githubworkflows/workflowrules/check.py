"""
Check a workflow against every rule, less what its comments silence.

A finding is silenced by a comment on its line or the line
above, naming the rule and the reason:

    name: renovate-mise-lock  # iglootools: ignore=manual-dispatch <reason>
"""

from iglootools.foundation import ignorecomments
from iglootools.standards.githubworkflows.workflowfacts import Job, Workflow
from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)
from iglootools.standards.githubworkflows.workflowrules.naming import (
    check_description,
    check_job_name,
    check_name,
)
from iglootools.standards.githubworkflows.workflowrules.releasing import (
    check_publishing,
    check_release_dry_run,
    check_release_queue,
)
from iglootools.standards.githubworkflows.workflowrules.shared import (
    check_dependency_submission,
    check_shared_tag,
)
from iglootools.standards.githubworkflows.workflowrules.toolsetup import (
    MISE_ACTION,
    check_mise_step,
    check_uv_locked,
    check_version_input,
    check_version_pin,
)
from iglootools.standards.githubworkflows.workflowrules.triggers import (
    check_concurrency,
    check_dispatch,
    check_path_filters,
)


def check_workflow(
    workflow: Workflow,
    *,
    uses_uv: bool = False,
) -> list[WorkflowFinding]:
    """
    Return what *workflow* breaks, less the findings its comments silence.

    *uses_uv* says the project has a `uv.lock`, which its CI must not re-resolve.
    """
    findings = [
        *(check_uv_locked(workflow) if uses_uv else []),
        *check_name(workflow),
        *check_description(workflow),
        *check_dispatch(workflow),
        *check_concurrency(workflow),
        *check_release_queue(workflow),
        *check_release_dry_run(workflow),
        *check_dependency_submission(workflow),
        *check_path_filters(workflow),
        *(finding for job in workflow.jobs for finding in check_job(workflow, job)),
        *(
            finding
            for job in workflow.jobs
            for finding in check_version_input(workflow, job)
        ),
    ]
    ignores = ignorecomments.find(workflow.lines)
    rules = set(WorkflowRule)
    return [
        *(
            f
            for f in findings
            if not ignorecomments.silences(ignores, f.rule, f.line, rules)
        ),
        *(
            WorkflowFinding(
                workflow.path,
                ignore.line,
                WorkflowRule.INVALID_IGNORE,
                subject=ignore.rule,
            )
            for ignore in ignorecomments.invalid(ignores, rules)
        ),
    ]


def check_job(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    """Check a job's name, and its `jdx/mise-action` steps."""
    return [
        *check_job_name(workflow.path, job),
        *(
            finding
            for step in job.steps
            if step.uses is not None and step.uses.split("@")[0] == MISE_ACTION
            for finding in check_mise_step(workflow, step)
        ),
        *(
            finding
            for call_input in job.call_inputs
            if call_input.name == "version"
            for finding in check_version_pin(workflow, call_input)
        ),
        *check_publishing(workflow, job),
        *check_shared_tag(workflow, job),
    ]
