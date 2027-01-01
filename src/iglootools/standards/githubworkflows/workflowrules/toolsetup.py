"""How a workflow sets up its tools: mise's version, and the uv lock."""

import re

from iglootools.standards.githubworkflows.workflowfacts import (
    Input,
    Job,
    Step,
    Workflow,
)
from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)
from iglootools.standards.githubworkflows.workflowrules.reading import report_line, runs

MISE_ACTION = "jdx/mise-action"


MISE_VERSION_MARKER = "# renovate: datasource=github-releases depName=jdx/mise"
"""The comment Renovate's custom manager reads the mise pin under (workflows.md)."""


SHARED_MISE_WORKFLOWS = frozenset(
    {
        "reusable-check-links.yml",
        "reusable-demo.yml",
        "reusable-renovate-mise-lock.yml",
        "reusable-retry-scheduled-workflows.yml",
    },
)
"""
Common's shared workflows that set mise up, and so take the caller's `version`.

tests/standards/githubworkflows/test_workflowrules.py checks it against the workflows
themselves.
"""


VERSION_FROM_INPUT = "${{ inputs.version }}"
"""How a shared workflow passes its caller's mise version on (shared-workflows.md)."""


_UV_LOCKED = re.compile(r"^\s*UV_LOCKED:")


_SYNCS = re.compile(r"\b(?:uv (?:run|sync)|mise (?:run|exec|deps))\b")
"""A command that syncs the environment from `uv.lock`, or that mise syncs before."""


def check_uv_locked(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check that a workflow running uv, or mise, which syncs with it, sets `UV_LOCKED`.

    With UV_LOCKED set, a stale lock fails the sync instead of being re-resolved on the
    runner (python-tooling.md › Assert the lock in CI).
    """
    syncs = any(runs(job, _SYNCS) for job in workflow.jobs)
    locked = any(_UV_LOCKED.match(line) for line in workflow.lines)
    return (
        [
            WorkflowFinding(
                workflow.path,
                report_line(workflow),
                WorkflowRule.UV_LOCKED,
                subject=workflow.path.name,
            ),
        ]
        if syncs and not locked
        else []
    )


def check_version_input(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    """
    Check that the mise version crosses a workflow call as an input named `version`.

    A shared workflow hands its `version` input to `jdx/mise-action`, and a caller of
    one that sets mise up passes `version`: the preset's Renovate manager reads the pin
    only from a literal `version:` line (shared-workflows.md › Pass the mise version).
    """
    handed_on = (
        [
            WorkflowFinding(
                workflow.path,
                version.line,
                WorkflowRule.VERSION_INPUT,
                subject=version.value,
                expected=VERSION_FROM_INPUT,
            )
            for step in job.steps
            if step.uses is not None
            and step.uses.split("@")[0] == MISE_ACTION
            and (version := step.input("version")) is not None
            and version.value != VERSION_FROM_INPUT
        ]
        if workflow.callable
        else []
    )
    called = job.calls.split("@")[0].rsplit("/", 1)[-1] if job.calls is not None else ""
    names = {call_input.name for call_input in job.call_inputs}
    return [
        *handed_on,
        *(
            [
                WorkflowFinding(
                    workflow.path,
                    job.line,
                    WorkflowRule.VERSION_INPUT,
                    subject=job.id,
                    expected="version",
                ),
            ]
            if called in SHARED_MISE_WORKFLOWS and "version" not in names
            else []
        ),
        *(
            WorkflowFinding(
                workflow.path,
                call_input.line,
                WorkflowRule.VERSION_INPUT,
                subject=call_input.name,
                expected="version",
            )
            for call_input in job.call_inputs
            if "mise" in call_input.name and call_input.name != "version"
        ),
    ]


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
