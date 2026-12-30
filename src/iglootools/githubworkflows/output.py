"""Word what the workflow rules find, and why a workflow cannot be generated."""

from pathlib import Path

from iglootools.githubworkflows import generate, lint
from iglootools.githubworkflows.workflowrules import listing, toolsetup
from iglootools.githubworkflows.workflowrules.model import WorkflowFinding, WorkflowRule
from iglootools.kebab import kebab

_FINDING_MESSAGES: dict[WorkflowRule, str] = {
    WorkflowRule.WORKFLOW_NAME: (
        "name: is {subject!r}; name the workflow after its file: name: {expected}"
    ),
    WorkflowRule.WORKFLOW_DESCRIPTION: (
        "no description: add a comment right after name: saying what it does"
    ),
    WorkflowRule.WORKFLOW_UNLISTED: (
        "not listed in the {section} section of {expected}"
    ),
    WorkflowRule.LISTED_WORKFLOW_MISSING: (
        "{subject} is listed, but {workflows_dir} has no such workflow"
    ),
    WorkflowRule.CI_SECTION_MISSING: ("no {section} section listing the workflows"),
    WorkflowRule.MANUAL_DISPATCH: (
        "no {subject} trigger: add it, so the workflow can be run on demand"
    ),
    WorkflowRule.DISPATCH_HINT: (
        "no comment saying how to run it by hand: "
        "add `# {expected} --ref <branch>` above workflow_dispatch"
    ),
    WorkflowRule.JOB_NAME: ("job {subject!r} runs ci-{expected}: name it {expected!r}"),
    WorkflowRule.ONE_CI_TASK: (
        "job {subject!r} runs several ci-* tasks ({expected}): "
        "run one, which chains the others"
    ),
    WorkflowRule.MISE_VERSION_PIN: (
        "pin the mise version in a version: line right under `{marker}`"
    ),
    WorkflowRule.MISE_INSTALL_ENV: (
        "install: false without env: false: add env: false"
    ),
    WorkflowRule.CONCURRENCY_MAIN: (
        "concurrency group {subject!r} cancels runs on main: give each commit on "
        "main its own group, keyed by its SHA"
    ),
    WorkflowRule.REUSABLE_CONCURRENCY: (
        "a reusable workflow sets concurrency: move it to each caller"
    ),
    WorkflowRule.VERSION_INPUT: (
        "pass the mise version as an input named {expected!r}, not {subject!r}"
    ),
    WorkflowRule.UV_LOCKED: (
        "runs a ci-* task without UV_LOCKED: 1 in its env, so a stale uv.lock is "
        "re-resolved instead of failing"
    ),
    WorkflowRule.RELEASE_QUEUE: (
        "releases, so a cancelled run leaves what no run can redo; queue it instead,"
        " with concurrency {expected} (group now {subject!r})"
    ),
    WorkflowRule.RELEASE_DRY_RUN: (
        "cuts a release by hand, so offer a boolean `dry-run` input on"
        " workflow_dispatch and pass it on as `${{{{ inputs.dry-run == true }}}}`"
        " (the input is {subject}; workflows.md › Offer a dry run on every workflow"
        " that cuts a release)"
    ),
    WorkflowRule.TRUSTED_PUBLISHING: (
        "publish to PyPI through trusted publishing: no {subject!r} input, and"
        " id-token: write on the job (pypi-publishing.md)"
    ),
    WorkflowRule.RELEASE_CHECKOUT: (
        "the publishing job's checkout needs {subject}: {expected}, or it builds"
        " something other than the tagged version (pypi-publishing.md)"
    ),
    WorkflowRule.SHARED_WORKFLOW_TAG: (
        "the comment after the shared workflow's SHA is {subject!r}; name the plain"
        " release tag, {expected} (shared-workflows.md)"
    ),
    WorkflowRule.SHARED_WORKFLOW_USED: (
        "call iglootools/common's {subject} rather than doing without or copying it"
        " (shared-workflows.md)"
    ),
    WorkflowRule.DEPENDENCY_SUBMISSION: (
        "calls the dependency graph submission without {subject} (shared-workflows.md)"
    ),
    WorkflowRule.PATH_FILTER: (
        "runs the checks, but its {subject} trigger sets {expected}: a change the"
        " filter leaves out skips every check, so drop it (workflows.md)"
    ),
    WorkflowRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no known rule, or gives no reason"
    ),
}


def format_finding(finding: WorkflowFinding, path: Path) -> str:
    """Return the line reporting *finding* in *path*: `path:line: message [rule]`."""
    message = _FINDING_MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
        section=listing.CI_SECTION,
        workflows_dir=lint.WORKFLOWS_DIR,
        marker=toolsetup.MISE_VERSION_MARKER,
    )
    return f"{path}:{finding.line}: {message} [{kebab(finding.rule)}]"


def describe_generate_error(error: generate.GenerateError) -> str:
    """Say why the workflows cannot be generated, and what to change."""
    match error.kind:
        case generate.GenerateErrorKind.NO_MISE_VERSION:
            return (
                f"{error.subject} pins mise, and no workflow under"
                f" {generate.WORKFLOWS_DIR} has a version under"
                f" `{generate.MISE_VERSION_MARKER}` to take: add one to"
                " .github/workflows/preflight.yml"
                " (workflows.md › Pin the mise version)."
            )
        case generate.GenerateErrorKind.UNKNOWN_HAND_WRITTEN:
            return (
                f"[tool.iglootools.workflows] hand-written names {error.subject}, which"
                " iglootools does not generate. Generated: "
                + ", ".join(sorted(generate.TEMPLATE_NAMES))
                + "."
            )
        case generate.GenerateErrorKind.UNSET_APT_PACKAGES:
            return (
                f"{generate.WORKFLOWS_DIR / error.subject} passes apt-packages, which"
                " generating it would drop. Name them in pyproject.toml as"
                " [tool.iglootools.demo] apt-packages, [] for none."
            )
        case generate.GenerateErrorKind.UNSCHEDULED_RETRY:
            name = error.subject.removesuffix(".yml")
            return (
                f"[tool.iglootools.workflows.retry.{name}] retries the scheduled runs"
                f" of {generate.WORKFLOWS_DIR / error.subject}, which is missing or"
                " has no schedule: trigger."
            )
        case generate.GenerateErrorKind.NO_PIN:
            return (
                "uv.lock does not lock the iglootools command, whose release the"
                " generated workflows call common at. Add it as a dev dependency"
                " (iglootools-cli.md), then run `uv lock`."
            )
