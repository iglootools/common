"""When a workflow runs: on demand, on which changes, and beside which runs."""

import re

from iglootools.githubworkflows.workflowfacts import Workflow
from iglootools.githubworkflows.workflowrules.model import WorkflowFinding, WorkflowRule
from iglootools.githubworkflows.workflowrules.reading import report_line
from iglootools.githubworkflows.workflowrules.shared import LOCK_REGENERATOR

DISPATCH_TRIGGERS = ("workflow_dispatch", "repository_dispatch")
"""The triggers that let a workflow run on demand, from the UI or the API."""


_RUNS_CHECKS = re.compile(
    r"\bmise run (?:ci-preflight|ci-build|preflight|lint|test)\b"
    r"|\biglootools repo (?:preflight|lint|test)\b",
)
"""A `run:` line that runs the project's checks: a ci-* task, a family or one check."""


CHECK_TRIGGERS = frozenset({"push", "pull_request", "pull_request_target"})
"""The triggers that run a workflow on a change, which a path filter narrows."""


def check_dispatch(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check the manual-dispatch triggers, and the comment saying how to run it by hand.

    A reusable workflow runs only when called, and a caller of the lock regenerator
    only on Renovate's branches, so neither needs the triggers.
    """
    exempt = workflow.callable or any(
        job.calls is not None and job.calls.split("@")[0].endswith(LOCK_REGENERATOR)
        for job in workflow.jobs
    )
    missing = (
        [] if exempt else [t for t in DISPATCH_TRIGGERS if t not in workflow.events]
    )
    hint = f"gh workflow run {workflow.path.name}"
    unhinted = "workflow_dispatch" in workflow.events and not any(
        hint in line for line in workflow.lines
    )
    return [
        *(
            WorkflowFinding(
                workflow.path,
                report_line(workflow),
                WorkflowRule.MANUAL_DISPATCH,
                subject=trigger,
            )
            for trigger in missing
        ),
        *(
            [
                WorkflowFinding(
                    workflow.path,
                    report_line(workflow),
                    WorkflowRule.DISPATCH_HINT,
                    subject=workflow.path.name,
                    expected=hint,
                ),
            ]
            if unhinted
            else []
        ),
    ]


def check_concurrency(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check where the concurrency group lives, and that it never cancels `main`.

    A reusable workflow leaves the group to its caller (shared-workflows.md › Keep
    triggers and concurrency in the caller). A group that cancels the run in flight
    gives each commit on `main` a group of its own, by its SHA, when a push to `main`
    starts the workflow (workflows.md › Supersede runs that can be redone).
    """
    concurrency = workflow.concurrency
    if concurrency is None:
        return []
    if workflow.callable:
        return [
            WorkflowFinding(
                workflow.path,
                concurrency.line,
                WorkflowRule.REUSABLE_CONCURRENCY,
                subject=workflow.path.name,
            ),
        ]
    cancels_main = (
        concurrency.cancel_in_progress
        and workflow.pushes_main
        and "sha" not in concurrency.group
    )
    return (
        [
            WorkflowFinding(
                workflow.path,
                concurrency.line,
                WorkflowRule.CONCURRENCY_MAIN,
                subject=concurrency.group,
            ),
        ]
        if cancels_main
        else []
    )


def runs_checks(workflow: Workflow) -> bool:
    """Whether a job of *workflow* runs the project's checks, from a `run:` step."""
    return any(
        _RUNS_CHECKS.search(line)
        for job in workflow.jobs
        for step in job.steps
        for line in step.script
    )


def check_path_filters(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check that a workflow running the checks filters no change trigger by path.

    A filter skips the run for a change it leaves out, and the tests a check runs can
    read any file, so no filter is safe (workflows.md › Filter no trigger that runs the
    checks by path). A workflow that runs no check, such as the dependency graph
    submission, may filter.
    """
    if not runs_checks(workflow):
        return []
    return [
        WorkflowFinding(
            workflow.path,
            path_filter.line,
            WorkflowRule.PATH_FILTER,
            subject=path_filter.event,
            expected=path_filter.key,
        )
        for path_filter in workflow.path_filters
        if path_filter.event in CHECK_TRIGGERS
    ]
