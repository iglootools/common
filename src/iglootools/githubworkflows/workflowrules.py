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
from pathlib import Path, PurePosixPath

from iglootools import ignorecomments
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
    CONCURRENCY_MAIN = "concurrency-main"
    REUSABLE_CONCURRENCY = "reusable-concurrency"
    VERSION_INPUT = "version-input"
    UV_LOCKED = "uv-locked"
    RELEASE_QUEUE = "release-queue"
    RELEASE_DRY_RUN = "release-dry-run"
    TRUSTED_PUBLISHING = "trusted-publishing"
    RELEASE_CHECKOUT = "release-checkout"
    SHARED_WORKFLOW_TAG = "shared-workflow-tag"
    SHARED_WORKFLOW_USED = "shared-workflow-used"
    DEPENDENCY_SUBMISSION = "dependency-submission"
    PATH_FILTER = "path-filter"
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

SHARED_MISE_WORKFLOWS = frozenset(
    {
        "reusable-check-links.yml",
        "reusable-demo.yml",
        "reusable-renovate-mise-lock.yml",
    },
)
"""
Common's shared workflows that set mise up, and so take the caller's `version`.

tests/githubworkflows/test_workflowrules.py checks it against the workflows themselves.
"""

VERSION_FROM_INPUT = "${{ inputs.version }}"
"""How a shared workflow passes its caller's mise version on (shared-workflows.md)."""

PYPI_PUBLISH = "pypa/gh-action-pypi-publish"
CHECKOUT = "actions/checkout"
RELEASE_WORKFLOW = "reusable-release.yml"
RELEASE_TASKS = frozenset({"ci-release", "ci-publish", "ci-deploy"})
"""The `ci-*` tasks that write what no later run can redo (workflows.md)."""
CUT_TASK = "ci-release"
"""The `ci-*` task that tags a release, as the shared release workflow does."""
DRY_RUN = "dry-run"
"""The dispatch input that rehearses a release (workflows.md › Offer a dry run)."""

COMMON_WORKFLOWS = "iglootools/common/.github/workflows/"
UV_SUBMISSION = "reusable-uv-dependency-submission.yml"
LINK_CHECKER = "reusable-check-links.yml"
LYCHEE_ACTION = "lycheeverse/lychee-action"
WORKFLOWS_DIRECTORY = Path(".github/workflows")

_ID_TOKEN = re.compile(r"^\s*id-token:\s*write\b")
_VERSION_COMMENT = re.compile(r"#\s*(\S+)")
_LYCHEE_COMMAND = re.compile(r"(?:^|run:|&&|;|\|)\s*lychee\b")

CI_SECTION = "Workflows"
"""The heading of the section that lists a project's workflows, at any level."""

_CI_TASK = re.compile(r"\bmise run (ci-[\w-]+)")
_RUNS_CHECKS = re.compile(
    r"\bmise run (?:ci-preflight|ci-build|preflight|lint|test)\b"
    r"|\biglootools repo (?:preflight|lint|test)\b",
)
"""A `run:` line that runs the project's checks: a ci-* task, a family or one check."""
CHECK_TRIGGERS = frozenset({"push", "pull_request", "pull_request_target"})
"""The triggers that run a workflow on a change, which a path filter narrows."""
_HEADING = re.compile(r"^(?P<level>#{1,6})\s+(?P<title>.+?)\s*$")
_LISTED_FILE = re.compile(r"`([^`/]+\.ya?ml)`")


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


_UV_LOCKED = re.compile(r"^\s*UV_LOCKED:")


def check_uv_locked(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check that a workflow running a `ci-*` task sets `UV_LOCKED`.

    Each `ci-*` task installs first, which syncs the environment from `uv.lock`; with
    UV_LOCKED set, a stale lock fails the sync instead of being re-resolved on the
    runner (python-tooling.md › Assert the lock in CI).
    """
    runs_ci = any(ci_tasks(job) for job in workflow.jobs)
    locked = any(_UV_LOCKED.match(line) for line in workflow.lines)
    return (
        [
            WorkflowFinding(
                workflow.path,
                _anchor(workflow),
                WorkflowRule.UV_LOCKED,
                subject=workflow.path.name,
            ),
        ]
        if runs_ci and not locked
        else []
    )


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
        *check_publishing(workflow, job),
        *check_shared_tag(workflow, job),
    ]


def _action(step: Step) -> str | None:
    return step.uses.split("@")[0] if step.uses is not None else None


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
    callers = [job for job in workflow.jobs if _called(job).endswith(UV_SUBMISSION)]
    if not callers:
        return []
    anchor = _anchor(workflow)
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


def _called(job: Job) -> str:
    return (job.calls or "").split("@")[0]


def job_lines(workflow: Workflow, job: Job) -> list[str]:
    """Return the lines of *job*, from its id to the next job's or the file's end."""
    later = sorted(other.line for other in workflow.jobs if other.line > job.line)
    end = later[0] - 1 if later else len(workflow.lines)
    return list(workflow.lines[job.line - 1 : end])


def releases(workflow: Workflow) -> bool:
    """
    Whether *workflow* writes what a run killed partway leaves for no run to redo.

    It publishes to PyPI, calls the shared release workflow, or runs a `ci-*` task
    that releases, publishes or deploys.
    """
    return any(
        any(_action(step) == PYPI_PUBLISH for step in job.steps)
        or _called(job).endswith(RELEASE_WORKFLOW)
        or RELEASE_TASKS.intersection(ci_tasks(job))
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
                concurrency.line if concurrency is not None else _anchor(workflow),
                WorkflowRule.RELEASE_QUEUE,
                subject=concurrency.group if concurrency is not None else "none",
                expected="group: ${{ github.workflow }}, cancel-in-progress: false",
            ),
        ]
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


def cuts_release(workflow: Workflow) -> bool:
    """Whether *workflow* tags a release: it calls the shared one or runs ci-release."""
    return any(
        _called(job).endswith(RELEASE_WORKFLOW) or CUT_TASK in ci_tasks(job)
        for job in workflow.jobs
    )


def check_release_dry_run(workflow: Workflow) -> list[WorkflowFinding]:
    """
    Check that a release started by hand can be rehearsed with a `dry-run` input.

    The input is declared on `workflow_dispatch` and used: passed to the shared release
    workflow, or read by the step running ci-release (workflows.md › Offer a dry run on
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
            _anchor(workflow),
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
    publishes = [step for step in job.steps if _action(step) == PYPI_PUBLISH]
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
    wanted = [("fetch-depth", "0"), ("fetch-tags", "true")]
    if "workflow_run" in workflow.events:
        wanted.append(("ref", "github.event.workflow_run.head_sha"))
    findings: list[WorkflowFinding] = []
    for step in job.steps:
        if _action(step) != CHECKOUT:
            continue
        for name, value in wanted:
            given = step.input(name)
            if given is None or value not in given.value:
                findings.append(
                    WorkflowFinding(
                        workflow.path,
                        step.line,
                        WorkflowRule.RELEASE_CHECKOUT,
                        subject=name,
                        expected=value,
                    ),
                )
    return findings


def check_shared_tag(workflow: Workflow, job: Job) -> list[WorkflowFinding]:
    """
    Check that a call to a shared workflow names its plain `v*` release in a comment.

    Not `iglootools--v*`, the tag the plugin installs by (shared-workflows.md › Pin
    `uses:` to the commit a `v*` tag names).
    """
    if not _called(job).startswith(COMMON_WORKFLOWS):
        return []
    findings: list[WorkflowFinding] = []
    for offset, line in enumerate(job_lines(workflow, job)):
        if COMMON_WORKFLOWS not in line or "uses:" not in line:
            continue
        comment = _VERSION_COMMENT.search(line.split("@", 1)[-1])
        if comment is None or not re.fullmatch(r"v\d[\w.-]*", comment[1]):
            findings.append(
                WorkflowFinding(
                    workflow.path,
                    job.line + offset,
                    WorkflowRule.SHARED_WORKFLOW_TAG,
                    subject=comment[1] if comment is not None else "no comment",
                    expected="v<version>",
                ),
            )
    return findings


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
    called = {_called(job).rsplit("/", 1)[-1] for w in workflows for job in w.jobs}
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
        if _action(step) == LYCHEE_ACTION
        or any(_LYCHEE_COMMAND.search(line) for line in step.script)
    ]
    return [*missing, *copies]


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
    tasks = [str(task) for line in step.script for task in _CI_TASK.findall(line)]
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
