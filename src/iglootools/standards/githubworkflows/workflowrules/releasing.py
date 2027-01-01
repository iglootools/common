"""How a workflow that releases queues, rehearses and publishes."""

import re

from iglootools.standards.githubworkflows.workflowfacts import Job, Workflow
from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)
from iglootools.standards.githubworkflows.workflowrules.reading import (
    action,
    called_workflow,
    job_lines,
    report_line,
    runs,
)

PYPI_PUBLISH = "pypa/gh-action-pypi-publish"


CHECKOUT = "actions/checkout"


RELEASE_WORKFLOW = "reusable-release.yml"


PUBLISHING_ACTIONS = frozenset({PYPI_PUBLISH, "actions/deploy-pages"})
"""The actions that write what no later run can redo (workflows.md)."""


_CUTS = re.compile(r"\b(?:semantic-release|gh release create)\b")
"""A command that tags a release, as the shared release workflow does."""


_PUBLISHES = re.compile(r"\b(?:p?npm|uv|yarn) publish\b|\btwine upload\b")
"""A command that uploads a package to an index, which takes a version once."""


DRY_RUN = "dry-run"
"""The dispatch input that rehearses a release (workflows.md › Offer a dry run)."""


_ID_TOKEN = re.compile(r"^\s*id-token:\s*write\b")


def releases(workflow: Workflow) -> bool:
    """
    Whether *workflow* writes what a run killed partway leaves for no run to redo.

    It cuts a release, publishes a package to an index, or deploys to GitHub Pages.
    """
    return cuts_release(workflow) or any(
        any(action(step) in PUBLISHING_ACTIONS for step in job.steps)
        or runs(job, _PUBLISHES)
        for job in workflow.jobs
    )


def check_release_queue(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check that a workflow that releases queues its runs rather than cancel them.

    Its group carries no ref or SHA, so runs aimed at the same version from different
    triggers cannot overlap (workflows.md › Queue runs whose partial state cannot be
    redone). A reusable workflow leaves concurrency to its caller.
    """
    if workflow.callable or not releases(workflow):
        return []
    concurrency = workflow.concurrency
    queued = (
        concurrency is not None
        and not concurrency.cancel_in_progress
        and not any(part in concurrency.group for part in ("ref", "sha"))
    )
    return (
        []
        if queued
        else [
            WorkflowFinding(
                workflow.path,
                concurrency.line if concurrency is not None else report_line(workflow),
                WorkflowRule.RELEASE_QUEUE,
                subject=concurrency.group if concurrency is not None else "none",
                expected="group: ${{ github.workflow }}, cancel-in-progress: false",
            ),
        ]
    )


def cuts_release(workflow: Workflow) -> bool:
    """
    Whether *workflow* tags a release.

    It calls the shared release workflow, or runs semantic-release or `gh release
    create` itself.
    """
    return any(
        called_workflow(job).endswith(RELEASE_WORKFLOW) or runs(job, _CUTS)
        for job in workflow.jobs
    )


def check_release_dry_run(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check that a release started by hand can be rehearsed with a `dry-run` input.

    The input is declared on `workflow_dispatch` and used: passed to the shared release
    workflow, or read by the step that releases (workflows.md › Offer a dry run on
    every workflow that cuts a release). A reusable workflow leaves it to its caller.
    """
    if (
        workflow.callable
        or "workflow_dispatch" not in workflow.events
        or not cuts_release(workflow)
    ):
        return []
    used = any(f"inputs.{DRY_RUN}" in line for line in workflow.lines)
    if DRY_RUN in workflow.dispatch_inputs and used:
        return []
    return [
        WorkflowFinding(
            workflow.path,
            report_line(workflow),
            WorkflowRule.RELEASE_DRY_RUN,
            subject="declared" if DRY_RUN in workflow.dispatch_inputs else "missing",
        ),
    ]


def check_publishing(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    """
    Check a job that publishes to PyPI: trusted publishing, and what it checks out.

    No `password:` and `id-token: write` on the job (pypi-publishing.md › Publish
    with trusted publishing); a checkout with the history and tags, and under
    `workflow_run` the commit the release tagged (› Check out the released commit).
    """
    publishes = [step for step in job.steps if action(step) == PYPI_PUBLISH]
    if not publishes:
        return []
    token = [
        WorkflowFinding(
            workflow.path,
            password.line,
            WorkflowRule.TRUSTED_PUBLISHING,
            subject="password",
        )
        for step in publishes
        if (password := step.input("password")) is not None
    ]
    oidc = (
        []
        if any(_ID_TOKEN.match(line) for line in job_lines(workflow, job))
        else [
            WorkflowFinding(
                workflow.path,
                job.line,
                WorkflowRule.TRUSTED_PUBLISHING,
                subject=job.id,
                expected="id-token: write",
            ),
        ]
    )
    return [*token, *oidc, *_check_release_checkout(workflow, job)]


def _check_release_checkout(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    wanted = [
        ("fetch-depth", "0"),
        ("fetch-tags", "true"),
        *(
            [("ref", "github.event.workflow_run.head_sha")]
            if "workflow_run" in workflow.events
            else []
        ),
    ]
    return [
        WorkflowFinding(
            workflow.path,
            step.line,
            WorkflowRule.RELEASE_CHECKOUT,
            subject=name,
            expected=value,
        )
        for step in job.steps
        if action(step) == CHECKOUT
        for name, value in wanted
        if (given := step.input(name)) is None or value not in given.value
    ]
