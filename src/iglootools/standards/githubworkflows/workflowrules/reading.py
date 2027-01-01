"""What several rules read of a workflow: its actions, calls and commands."""

import re

from iglootools.standards.githubworkflows.workflowfacts import Job, Step, Workflow

_CHECK_COMMAND = re.compile(
    r"\biglootools repo (?:checks (?P<family>preflight|lint|test)"
    r"|python (?P<build>build))(?![\w-])(?: (?P<check>[a-z][\w-]*))?(?P<rest>[^|&;]*)",
)
"""A command that runs the project's checks, or builds and verifies its package."""

_TEST_RUNTIME = re.compile(r"--test-runtime[ =](?P<name>[a-z][\w-]*)")
"""The runtime a command tests on, when it names one rather than a variable."""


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


def check_commands(step: Step) -> list[str]:
    """
    Return the job name that each command of *step* running the checks gives.

    `preflight`, `preflight-quick` with `--quick`, `lint` and `test`, with the check
    or the test runtime when one is named (`test-integration-fs`, `test-wsl2`), and
    `build` for `repo python build`.
    """
    return [
        _job_name(found)
        for line in step.script
        for found in _CHECK_COMMAND.finditer(line)
    ]


def _job_name(found: re.Match[str]) -> str:
    family = str(found["family"] or found["build"])
    runtime = _TEST_RUNTIME.search(found["rest"])
    named = [str(found["check"] or ""), str(runtime["name"]) if runtime else ""]
    if family == "preflight":
        quick = "--quick" in found["rest"].split()
        return "preflight-quick" if quick else family
    return "-".join([family, *filter(None, named)])


def runs(job: Job, command: re.Pattern[str]) -> bool:
    """Whether a `run:` step of *job* has a line *command* is found in."""
    return any(command.search(line) for step in job.steps for line in step.script)
