"""
The rules of workflows.md that jactionlint has no check for.

Each rule judges the facts jactionlint exports (workflowfacts.py) and returns findings
as values, worded by the CLI. A finding is silenced by a comment on its line or the line
above, naming the rule and the reason:

    name: renovate-mise-lock  # iglootools: ignore=manual-dispatch <reason>

A rule that would not fit a whole family of workflows says so in its own check rather
than asking each project to silence it: a reusable workflow is never dispatched, and a
job whose last step is an action is named after what it delivers, not the task before
it.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from iglootools.githubworkflows.workflowfacts import Input, Job, Step, Workflow


class WorkflowRule(StrEnum):
    """A rule a workflow, or the list of workflows, breaks."""

    WORKFLOW_NAME = "workflow-name"
    WORKFLOW_DESCRIPTION = "workflow-description"
    WORKFLOW_UNLISTED = "workflow-unlisted"
    LISTED_WORKFLOW_MISSING = "listed-workflow-missing"
    CI_SECTION_MISSING = "ci-section-missing"
    MANUAL_DISPATCH = "manual-dispatch"
    DISPATCH_HINT = "dispatch-hint"
    JOB_NAME = "job-name"
    ONE_CI_TASK = "one-ci-task"
    MISE_VERSION_PIN = "mise-version-pin"
    MISE_INSTALL_ENV = "mise-install-env"
    INVALID_IGNORE = "invalid-ignore"


@dataclass(frozen=True)
class WorkflowFinding:
    """
    A broken rule, at a line of a file (1-based), with what it concerns.

    *subject* is what the rule found (the name, the job, the missing trigger, the file),
    and *expected* what it should be, when the rule knows.
    """

    path: Path
    line: int
    rule: WorkflowRule
    subject: str
    expected: str | None = None


DISPATCH_TRIGGERS = ("workflow_dispatch", "repository_dispatch")
"""The triggers that let a workflow run on demand, from the UI or the API."""

MISE_ACTION = "jdx/mise-action"
MISE_VERSION_MARKER = "# renovate: datasource=github-releases depName=jdx/mise"
"""The comment Renovate's custom manager reads the mise pin under (workflows.md)."""

LOCK_REGENERATOR = "reusable-renovate-mise-lock.yml"
"""
The shared workflow that pushes a regenerated lock to the branch it runs on.

Its callers run on Renovate's branches only: dispatched on any other, the run would push
there, `main` included.
"""

CI_SECTION = "Workflows"
"""The heading of the section that lists a project's workflows, at any level."""

_IGNORE = re.compile(r"#\s*iglootools:\s*ignore=(?P<rule>[\w-]+)(?P<reason>.*)$")
_CI_TASK = re.compile(r"\bmise run (ci-[\w-]+)")
_HEADING = re.compile(r"^(?P<level>#{1,6})\s+(?P<title>.+?)\s*$")
_LISTED_FILE = re.compile(r"`([^`/]+\.ya?ml)`")


def check_workflow(workflow: Workflow) -> list[WorkflowFinding]:
    """Return what *workflow* breaks, less the findings its comments silence."""
    findings = [
        *check_name(workflow),
        *check_description(workflow),
        *check_dispatch(workflow),
        *(finding for job in workflow.jobs for finding in check_job(workflow, job)),
    ]
    ignores = _ignores(workflow)
    return [
        *(f for f in findings if not _is_ignored(f, ignores)),
        *_invalid_ignores(workflow, ignores),
    ]


def _anchor(workflow: Workflow) -> int:
    """Return the line a finding about the whole workflow is at: `name:`, or 1."""
    return workflow.name_line or 1


def check_name(workflow: Workflow) -> list[WorkflowFinding]:
    """Check that `name:` is the file's stem (workflows.md › Name every workflow)."""
    return (
        []
        if workflow.name == workflow.path.stem
        else [
            WorkflowFinding(
                workflow.path,
                _anchor(workflow),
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
                _anchor(workflow),
                WorkflowRule.WORKFLOW_DESCRIPTION,
                subject=workflow.path.name,
            ),
        ]
    )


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
                _anchor(workflow),
                WorkflowRule.MANUAL_DISPATCH,
                subject=trigger,
            )
            for trigger in missing
        ),
        *(
            [
                WorkflowFinding(
                    workflow.path,
                    _anchor(workflow),
                    WorkflowRule.DISPATCH_HINT,
                    subject=workflow.path.name,
                    expected=hint,
                ),
            ]
            if unhinted
            else []
        ),
    ]


def check_job(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    """Check a job's name, its `ci-*` task, and its `jdx/mise-action` steps."""
    return [
        *check_job_tasks(workflow.path, job),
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
    ]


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


def check_job_tasks(path: Path, job: Job) -> list[WorkflowFinding]:
    """
    Check that a job runs one `ci-*` task, and is named after it.

    The name is checked only when the task is the job's last step. A job that goes on
    to an action, such as publishing what `ci-build` built, is named after that.
    """
    tasks = ci_tasks(job)
    last = job.steps[-1] if job.steps else None
    named_after = _last_task(last) if last is not None else None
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


def _last_task(step: Step) -> str | None:
    tasks = [task for line in step.script for task in _CI_TASK.findall(line)]
    return tasks[-1] if step.uses is None and tasks else None


def check_mise_step(workflow: Workflow, step: Step) -> list[WorkflowFinding]:
    """Check a `jdx/mise-action` step's version pin, and `install: false`."""
    version = step.input("version")
    install = step.input("install")
    env = step.input("env")
    return [
        *(
            check_version_pin(workflow, version)
            if version is not None
            else [
                WorkflowFinding(
                    workflow.path,
                    step.line,
                    WorkflowRule.MISE_VERSION_PIN,
                    subject=MISE_ACTION,
                ),
            ]
        ),
        *(
            [
                WorkflowFinding(
                    workflow.path,
                    install.line,
                    WorkflowRule.MISE_INSTALL_ENV,
                    subject=MISE_ACTION,
                ),
            ]
            if install is not None
            and install.value == "false"
            and (env is None or env.value != "false")
            else []
        ),
    ]


def check_version_pin(workflow: Workflow, version: Input) -> list[WorkflowFinding]:
    """
    Check that a mise `version:` sits right under the Renovate marker.

    A version passed on from an input (`${{ inputs.version }}`) is pinned where the
    caller writes it, so only a literal one is checked.
    """
    above = workflow.lines[version.line - 2].strip() if version.line > 1 else ""
    return (
        []
        if version.value.startswith("${{") or above == MISE_VERSION_MARKER
        else [
            WorkflowFinding(
                workflow.path,
                version.line,
                WorkflowRule.MISE_VERSION_PIN,
                subject=version.value,
            ),
        ]
    )


@dataclass(frozen=True)
class _Ignore:
    line: int
    rule: str
    reason: str
    covers: frozenset[int]


def _ignores(workflow: Workflow) -> list[_Ignore]:
    """
    Find the ignore comments, and the lines each covers.

    A comment at the end of a line covers that line. One alone on its line covers the
    line under it.
    """
    return [
        _Ignore(
            line=number,
            rule=match["rule"],
            reason=match["reason"].strip(),
            covers=frozenset([number + 1 if text.lstrip().startswith("#") else number]),
        )
        for number, text in enumerate(workflow.lines, start=1)
        if (match := _IGNORE.search(text)) is not None
    ]


def _is_valid(ignore: _Ignore) -> bool:
    return ignore.rule in set(WorkflowRule) and bool(ignore.reason)


def _is_ignored(finding: WorkflowFinding, ignores: Sequence[_Ignore]) -> bool:
    return any(
        _is_valid(ignore)
        and ignore.rule == finding.rule
        and finding.line in ignore.covers
        for ignore in ignores
    )


def _invalid_ignores(
    workflow: Workflow,
    ignores: Sequence[_Ignore],
) -> list[WorkflowFinding]:
    return [
        WorkflowFinding(
            workflow.path,
            ignore.line,
            WorkflowRule.INVALID_IGNORE,
            subject=ignore.rule,
        )
        for ignore in ignores
        if not _is_valid(ignore)
    ]


def check_listing(
    workflows: Sequence[Path],
    doc_path: Path,
    doc: str | None,
) -> list[WorkflowFinding]:
    """
    Check that the Workflows section of *doc* lists every workflow.

    A workflow is listed when its file name appears, in backticks, in the first cell of
    a row of a table in that section. *doc* is None when the document does not exist.
    """
    rows = _ci_rows(doc.splitlines()) if doc is not None else None
    if rows is None:
        return [
            WorkflowFinding(
                doc_path,
                1,
                WorkflowRule.CI_SECTION_MISSING,
                subject=CI_SECTION,
            ),
        ]
    listed = {name: line for line, names in rows for name in names}
    names = {path.name for path in workflows}
    return [
        *(
            WorkflowFinding(
                path,
                1,
                WorkflowRule.WORKFLOW_UNLISTED,
                subject=path.name,
                expected=str(doc_path),
            )
            for path in workflows
            if path.name not in listed
        ),
        *(
            WorkflowFinding(
                doc_path,
                line,
                WorkflowRule.LISTED_WORKFLOW_MISSING,
                subject=name,
            )
            for name, line in listed.items()
            if name not in names
        ),
    ]


def _ci_rows(lines: Sequence[str]) -> list[tuple[int, list[str]]] | None:
    """
    Return the file names in the first cell of each table row of the CI section.

    Each row comes with its line number. None when the document has no such section.
    """
    start = next(
        (
            (number, len(match["level"]))
            for number, line in enumerate(lines, start=1)
            if (match := _HEADING.match(line)) is not None
            and match["title"] == CI_SECTION
        ),
        None,
    )
    if start is None:
        return None
    number, level = start
    section = [(n, line) for n, line in enumerate(lines, start=1) if n > number]
    end = next(
        (
            n
            for n, line in section
            if (match := _HEADING.match(line)) is not None
            and len(match["level"]) <= level
        ),
        len(lines) + 1,
    )
    return [
        (n, _LISTED_FILE.findall(line.split("|")[1]))
        for n, line in section
        if n < end and line.startswith("|") and line.count("|") > 1
    ]
