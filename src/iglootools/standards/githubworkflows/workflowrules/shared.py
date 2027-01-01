"""How a project calls common's shared workflows, and which it must."""

import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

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
)

LOCK_REGENERATOR = "reusable-renovate-mise-lock.yml"
"""
The shared workflow that pushes a regenerated lock to the branch it runs on.

Its callers run on Renovate's branches only: dispatched on any other, the run would push
there, `main` included.
"""


COMMON_WORKFLOWS = "iglootools/common/.github/workflows/"


UV_SUBMISSION = "reusable-uv-dependency-submission.yml"


LINK_CHECKER = "reusable-check-links.yml"


LYCHEE_ACTION = "lycheeverse/lychee-action"


WORKFLOWS_DIRECTORY = Path(".github/workflows")


_VERSION_COMMENT = re.compile(r"#\s*(\S+)")


_LYCHEE_COMMAND = re.compile(r"(?:^|run:|&&|;|\|)\s*lychee\b")


UV_LOCK = "uv.lock"


_EMPTY_PERMISSIONS = (("*", "none"),)


def check_dependency_submission(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check a caller of the dependency graph submission against shared-workflows.md.

    It must run on a push to main that changes uv.lock, so the graph follows the lock,
    and on a schedule, so a broken submission surfaces on its own. Its job must hold
    `contents: write`, which the snapshot API needs, and nothing else may share it: no
    workflow-level permissions, and no other job.
    """
    callers = [
        job for job in workflow.jobs if called_workflow(job).endswith(UV_SUBMISSION)
    ]
    if not callers:
        return []
    anchor = report_line(workflow)
    paths = workflow.push_paths
    wanted = [
        (
            workflow.pushes_main
            and (
                paths is None
                or any(PurePosixPath(UV_LOCK).full_match(path) for path in paths)
            ),
            anchor,
            "a push trigger on main that changes uv.lock",
        ),
        ("schedule" in workflow.events, anchor, "a schedule, as a weekly floor"),
        (
            workflow.permissions == _EMPTY_PERMISSIONS,
            anchor,
            "`permissions: {}` at workflow level",
        ),
        *(
            (
                ("contents", "write") in job.permissions,
                job.line,
                "`contents: write` on its job",
            )
            for job in callers
        ),
        *(
            (False, job.line, f"a workflow of its own: job {job.id!r} shares it")
            for job in workflow.jobs
            if job not in callers
        ),
    ]
    return [
        WorkflowFinding(
            workflow.path,
            line,
            WorkflowRule.DEPENDENCY_SUBMISSION,
            subject=subject,
        )
        for met, line, subject in wanted
        if not met
    ]


def check_shared_tag(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    """
    Check that a call to a shared workflow names its plain `v*` release in a comment.

    Not `iglootools--v*`, the tag the plugin installs by (shared-workflows.md › Pin
    `uses:` to the commit a `v*` tag names).
    """
    if not called_workflow(job).startswith(COMMON_WORKFLOWS):
        return []
    return [
        WorkflowFinding(
            workflow.path,
            job.line + offset,
            WorkflowRule.SHARED_WORKFLOW_TAG,
            subject=comment[1] if comment is not None else "no comment",
            expected="v<version>",
        )
        for offset, line in enumerate(job_lines(workflow, job))
        if COMMON_WORKFLOWS in line and "uses:" in line
        for comment in [_VERSION_COMMENT.search(line.split("@", 1)[-1])]
        if comment is None or not re.fullmatch(r"v\d[\w.-]*", comment[1])
    ]


def check_shared_workflows(
    workflows: Sequence[Workflow],
    *,
    uses_uv: bool,
    locks_mise: bool,
) -> list[WorkflowFinding]:
    """
    Check that the project calls the shared workflows its files call for.

    A `uv.lock` calls for the dependency graph submission, a `mise.lock` for the lock
    regenerator, and link checking is the shared checker's, never a copy of lychee
    (shared-workflows.md).
    """
    called = {
        called_workflow(job).rsplit("/", 1)[-1] for w in workflows for job in w.jobs
    }
    wanted = [
        (UV_SUBMISSION, uses_uv),
        (LOCK_REGENERATOR, locks_mise),
    ]
    missing = [
        WorkflowFinding(
            WORKFLOWS_DIRECTORY,
            1,
            WorkflowRule.SHARED_WORKFLOW_USED,
            subject=name,
        )
        for name, needed in wanted
        if needed and name not in called
    ]
    copies = [
        WorkflowFinding(
            workflow.path,
            step.line,
            WorkflowRule.SHARED_WORKFLOW_USED,
            subject=LINK_CHECKER,
            expected="a call",
        )
        for workflow in workflows
        if not workflow.callable
        for job in workflow.jobs
        for step in job.steps
        if action(step) == LYCHEE_ACTION
        or any(_LYCHEE_COMMAND.search(line) for line in step.script)
    ]
    return [*missing, *copies]
