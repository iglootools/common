"""
The `iglootools github-workflows` commands: what GitHub Actions workflows are and run.

`lint` checks the project's workflow files, and `generate` writes those generated from
common's templates; `checkout-release` and `link-report` are steps the workflows run, in
a release's jobs and in the shared link checker, and `retry-scheduled` the one the
shared retry workflow runs.
"""

import os
import shutil
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools import rules
from iglootools.checks import model, registry
from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, relative_path, tool_settings
from iglootools.github.client import GitHub, GitHubError
from iglootools.github.cliwiring.session import github_session
from iglootools.githubworkflows import (
    generate,
    linkreport,
    lint,
    releasetag,
    retries,
    workflowfacts,
    workflowrules,
)
from iglootools.githubworkflows.actions import (
    AnnotationLevel,
    append_outputs,
    format_annotation,
)
from iglootools.kebab import kebab
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure

app = typer.Typer(
    help="Lint the project's GitHub Actions workflows, and run their shared steps.",
    no_args_is_help=True,
)


GITHUB_OUTPUT_OPTION = typer.Option(
    "--github-output",
    envvar="GITHUB_OUTPUT",
    help="Step output file to append to; default: $GITHUB_OUTPUT.",
)


def _annotate(level: AnnotationLevel, message: str) -> None:
    say(format_annotation(level, message))


def _outputs(path: Path | None, values: dict[str, str]) -> None:
    if path is not None:
        append_outputs(path, values)


@app.command(
    "checkout-release",
    epilog=rules_epilog(rules.CHECK_OUT_RELEASE, rules.BUILD_FROM_TAG),
)
def checkout_release_cmd(
    ctx: typer.Context,
    tag: Annotated[
        str,
        typer.Option(
            help="Release tag to check out, such as v1.2.0; empty: the v* tag on HEAD.",
        ),
    ] = "",
    event: Annotated[
        str,
        typer.Option(
            envvar="GITHUB_EVENT_NAME",
            help="Event that started the run; default: $GITHUB_EVENT_NAME.",
        ),
    ] = "",
    github_output: Annotated[Path | None, GITHUB_OUTPUT_OPTION] = None,
    *,
    allow_untagged: Annotated[
        bool,
        typer.Option(
            "--allow-untagged",
            help="Build HEAD when there is no tag, rather than failing.",
        ),
    ] = False,
) -> None:
    """
    Check out the release a workflow run builds: the tag asked for, or the one on HEAD.

    For the jobs a release starts (publish, demo, a site deploy), right after
    actions/checkout. With no tag anywhere, a workflow_run sets the `skip` output, since
    the release run released nothing; any other run fails, unless --allow-untagged.
    Refuses a tag not shaped v<digit>… or that the repository does not have. Sets the
    `skip` and `tag` step outputs.
    """
    ensure(ctx, (requirements.GIT,))
    root = invocation(ctx).root
    plan = releasetag.plan_checkout(
        requested=tag,
        head_tag=releasetag.head_release_tag(root),
        event=event,
        allow_untagged=allow_untagged,
    )
    head = releasetag.short_head(root)
    match plan.action:
        case releasetag.CheckoutAction.SKIP:
            _annotate(
                AnnotationLevel.NOTICE,
                f"{head} carries no v* tag, so the release run did not release. "
                "Nothing to do.",
            )
            _outputs(github_output, {"skip": "true", "tag": ""})
        case releasetag.CheckoutAction.USE_HEAD:
            _annotate(
                AnnotationLevel.NOTICE,
                f"{head} carries no v* tag; building the branch head as dispatched.",
            )
            _outputs(github_output, {"skip": "false", "tag": ""})
        case releasetag.CheckoutAction.REFUSE:
            _annotate(
                AnnotationLevel.ERROR,
                f"{head} carries no v* tag. "
                "Dispatch with -f tag=vX.Y.Z, or --ref vX.Y.Z.",
            )
            raise typer.Exit(1)
        case releasetag.CheckoutAction.CHECKOUT:
            _checkout_release(root, plan.tag)
            _outputs(github_output, {"skip": "false", "tag": plan.tag})


def _checkout_release(root: Path, tag: str) -> None:
    if not releasetag.is_release_tag(root, tag):
        _annotate(
            AnnotationLevel.ERROR,
            f"{tag} is not a release tag of this repository.",
        )
        raise typer.Exit(1)
    try:
        releasetag.checkout_tag(root, tag)
    except releasetag.CheckoutError as error:
        _annotate(AnnotationLevel.ERROR, f"Could not check out {tag}: {error.detail}")
        raise typer.Exit(1) from None
    say(f"Checked out {tag} ({releasetag.short_head(root)}).")


def _run_url(environ: dict[str, str]) -> str:
    """Return the run's page, from the variables every Actions run sets, or empty."""
    parts = [environ.get(name, "") for name in _RUN_VARIABLES]
    return "{}/{}/actions/runs/{}".format(*parts) if all(parts) else ""


_RUN_VARIABLES = ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")


def _read_report(path: Path, root: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        warn(f"{relative_path(path, root)} exists but cannot be read: {error}")
        raise typer.Exit(1) from None


@app.command("link-report", epilog=rules_epilog(rules.LINK_CHECKER))
def link_report_cmd(
    ctx: typer.Context,
    *,
    report: Annotated[
        Path,
        typer.Option(help="lychee's Markdown report."),
    ] = Path("lychee/out.md"),
    title: Annotated[
        str,
        typer.Option(help="Title of the issue that reports broken links."),
    ] = "Link Checker Report",
    labels: Annotated[
        str,
        typer.Option(help="Comma-separated labels for that issue."),
    ] = "report, automated issue",
    repo: Annotated[
        str | None,
        typer.Option(
            "--repo",
            envvar="GITHUB_REPOSITORY",
            help="owner/name of the repository; default: $GITHUB_REPOSITORY, "
            "else the origin remote.",
        ),
    ] = None,
    run_url: Annotated[
        str | None,
        typer.Option(help="The run to link to; default: the current Actions run."),
    ] = None,
) -> None:
    """
    Keep one issue reporting broken links, from a lychee report.

    Files the issue when links are broken, or updates the open one, and closes it once
    none are. Fails, showing the report, when lychee did not complete a run, rather than
    filing an empty issue. Run by the shared link checker, reusable-check-links.yml.
    """
    root = invocation(ctx).root
    path = report if report.is_absolute() else root / report
    text = _read_report(path, root)
    outcome = linkreport.classify_report(text)
    if outcome == linkreport.LinkCheckOutcome.NOT_RAN:
        _annotate(
            AnnotationLevel.ERROR,
            f"lychee did not complete a run: {relative_path(path, root)} has no "
            "summary. Check the arguments in reusable-check-links.yml.",
        )
        say(text if text is not None else "(no report)")
        raise typer.Exit(1)
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    url = run_url if run_url is not None else _run_url(dict(os.environ))
    issue = linkreport.ReportIssue(
        repository,
        title,
        [label.strip() for label in labels.split(",") if label.strip()],
    )
    try:
        _act_on_report(
            github,
            issue,
            outcome,
            linkreport.fit_body(text or "", url),
            url,
        )
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None


def _act_on_report(
    github: GitHub,
    issue: linkreport.ReportIssue,
    outcome: linkreport.LinkCheckOutcome,
    body: str,
    run_url: str,
) -> None:
    open_report = linkreport.find_open_report(github, issue)
    action = linkreport.plan_report(
        broken=outcome == linkreport.LinkCheckOutcome.BROKEN,
        open_report=open_report,
    )
    slug = issue.repository.slug
    match (action, open_report):
        case (linkreport.ReportAction.CREATE, _):
            number = linkreport.file_report(github, issue, body)
            say(f"Broken links: filed {slug}#{number}.")
        case (linkreport.ReportAction.UPDATE, int() as number):
            linkreport.update_report(github, issue, number, body)
            say(f"Broken links: updated {slug}#{number}.")
        case (linkreport.ReportAction.CLOSE, int() as number):
            linkreport.close_report(github, issue, number, run_url)
            say(f"No broken links: closed {slug}#{number}.")
        case _:
            say("No broken links, and no open report.")


@app.command("retry-scheduled", epilog=rules_epilog(rules.RETRY_SCHEDULED))
def retry_scheduled_cmd(
    ctx: typer.Context,
    *,
    repo: Annotated[
        str | None,
        typer.Option(
            "--repo",
            envvar="GITHUB_REPOSITORY",
            help="owner/name of the repository; default: $GITHUB_REPOSITORY, "
            "else the origin remote.",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            "-n",
            help="Say which runs would be retried, and retry none.",
        ),
    ] = False,
) -> None:
    """
    Run failed scheduled runs again, for the type of failure the project names.

    For each tool.iglootools.workflows.retry table, looks at the workflow's last
    scheduled run, and starts its failed jobs again when the table covers the failure:
    GitHub had no runner free (no-runner), or any failure (failed). Gives up after the
    table's days and max-retries. A retry runs the commit the run was started on. Run
    every few hours by the shared retry workflow,
    reusable-retry-scheduled-workflows.yml.
    """
    policies = tool_settings(ctx).retries
    if not policies:
        say("No workflow has a tool.iglootools.workflows.retry policy.")
        return
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    outcomes = retries.retry_scheduled(
        github,
        repository,
        policies,
        now=datetime.now(UTC),
        dry_run=dry_run,
    )
    for outcome in outcomes:
        say(format_retry(outcome, dry_run=dry_run))
    if any(outcome.error is not None for outcome in outcomes):
        raise typer.Exit(1)


def format_retry(outcome: retries.Outcome, *, dry_run: bool) -> Text:
    """Return the line saying what was done about one workflow's last scheduled run."""
    name = outcome.policy.workflow
    url = "" if outcome.run is None else f": {outcome.run.url}"
    if outcome.error is not None:
        return marked(Mark.FAILED, f"{name}: {outcome.error.detail}")
    match outcome.decision:
        case retries.Decision.RETRY:
            does = "[dry-run] Would retry" if dry_run else "Retried"
            return marked(Mark.OK, f"{name}: {does} the last scheduled run{url}")
        case retries.Decision.NOT_FAILED:
            return marked(Mark.OK, f"{name}: the last scheduled run did not fail")
        case retries.Decision.NO_RUN | None:
            return marked(Mark.SKIPPED, f"{name}: no scheduled run yet")
        case retries.Decision.NOT_OVER:
            return marked(Mark.SKIPPED, f"{name}: the run is not over{url}")
        case retries.Decision.HAD_RUNNER:
            return marked(
                Mark.WARNING,
                f"{name}: left alone, it failed, but not for lack of a runner{url}",
            )
        case retries.Decision.TOO_OLD:
            days = outcome.policy.days
            return marked(
                Mark.WARNING,
                f"{name}: gave up, the run is more than {days} days old{url}",
            )
        case retries.Decision.OUT_OF_RETRIES:
            most = outcome.policy.max_retries
            return marked(Mark.WARNING, f"{name}: gave up after {most} retries{url}")


_ARBITRE_MISSING = 'arbitre not found. Pin it in mise.toml: arbitre = "3.1.0".'


@app.command("generate", epilog=rules_epilog(rules.GENERATE_CALLERS))
def generate_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when a generated workflow is missing or out of date; change"
            " nothing.",
        ),
    ] = False,
) -> None:
    """
    Write the workflows generated from iglootools/common's templates.

    The callers of the shared workflows the project's files call for: check-links.yml
    everywhere, renovate-mise-lock.yml with a mise.lock, uv-dependency-submission.yml
    with a uv.lock, release.yml in a Python package, demo.yml with a demo script,
    retry-scheduled-workflows.yml with a tool.iglootools.workflows.retry table. Each
    calls common at the release uv.lock resolved the iglootools command to, and keeps
    the mise version the file pins. `tool.iglootools.workflows.hand-written` lists
    those the project writes itself, which are left alone.
    """
    root = invocation(ctx).root
    context = model.read_context(
        root,
        generate.tracked_files(root),
        tool_settings(ctx),
    )
    try:
        found = generate.generate(
            root,
            registry.workflow_facts(context),
            pin=generate.resolve_pin(root, is_common=context.is_common),
        )
    except generate.GenerateError as error:
        warn(_describe_generate_error(error))
        raise typer.Exit(1) from None
    refused = [error for error in found if isinstance(error, generate.GenerateError)]
    stale = [
        workflow
        for workflow in found
        if isinstance(workflow, generate.Generated) and workflow.changed
    ]
    if check:
        for workflow in stale:
            state = "is missing" if workflow.current is None else "is out of date"
            warn(f"{workflow.path} {state}.")
        if stale:
            warn(
                "Run `mise run workflows` (or `iglootools github-workflows generate`).",
            )
    else:
        for path in generate.write(root, stale):
            say(f"Wrote {path}.")
    for error in refused:
        warn(_describe_generate_error(error))
    if refused or (check and stale):
        raise typer.Exit(1)
    if not stale:
        say(f"The {len(found)} generated workflow(s) are up to date.")


def _describe_generate_error(error: generate.GenerateError) -> str:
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


@app.command("lint", epilog=rules_epilog(rules.LINT_WORKFLOWS))
def lint_cmd(ctx: typer.Context) -> None:
    """
    Lint workflows, Dependabot config and actions, then the iglootools rules.

    Lints with arbitre, under the shared settings and the project's
    .github/arbitre.yaml, the .yml and .yaml files under .github/workflows/ (with
    shellcheck on each run: script), .github/dependabot.yml, every composite action
    and the Actions lock file. Then checks the workflows against the rules of
    workflows.md arbitre has no check for, and that docs/continuous-integration.md
    lists every workflow. Fails when shellcheck is
    missing rather than skipping it, as arbitre alone would, and while the project's
    settings are still at .github/jactionlint.yaml, which this would otherwise skip.
    """
    root = invocation(ctx).root
    files = lint.arbitre_files(root)
    if not files:
        say("No workflows, Dependabot config or actions to lint.")
        return
    if (root / lint.LEGACY_PROJECT_CONFIG).is_file():
        warn(
            f"{lint.LEGACY_PROJECT_CONFIG} is jactionlint's; arbitre reads"
            f" {lint.PROJECT_CONFIG}. Rename it:"
            f" git mv {lint.LEGACY_PROJECT_CONFIG} {lint.PROJECT_CONFIG}",
        )
        raise typer.Exit(1)
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        warn('shellcheck not found. Pin it in mise.toml: shellcheck = "0.11.0".')
        raise typer.Exit(1)
    say(f"Linting {len(files)} file(s) with arbitre")
    status = _run_arbitre(root, files, shellcheck)
    workflows = [path for path in files if lint.is_workflow(path)]
    findings = _check_workflows_or_exit(root, workflows) if workflows else []
    for finding in findings:
        say(format_finding(finding, root))
    match (status, findings):
        case (0, []):
            pass
        case (0, _):
            raise typer.Exit(1)
        case _:
            raise typer.Exit(status)


def _run_arbitre(root: Path, files: Sequence[Path], shellcheck: str) -> int:
    project_config = root / lint.PROJECT_CONFIG
    with tempfile.TemporaryDirectory() as scratch:
        config = Path(scratch, "arbitre.yaml")
        config.write_text(
            lint.compose_config(
                lint.SHARED_CONFIG,
                project_config if project_config.is_file() else None,
            ),
            encoding="utf-8",
        )
        try:
            return lint.run_in(
                lint.arbitre_command(files, shellcheck, config),
                root,
            )
        except FileNotFoundError:
            warn(_ARBITRE_MISSING)
            raise typer.Exit(1) from None


def _check_workflows_or_exit(
    root: Path,
    workflows: Sequence[Path],
) -> list[workflowrules.WorkflowFinding]:
    try:
        facts = workflowfacts.load_workflows(root, workflows)
    except FileNotFoundError:
        warn(_ARBITRE_MISSING)
        raise typer.Exit(1) from None
    except workflowfacts.WorkflowFactsError as error:
        warn(f"Could not read the workflows' facts: {error.stderr.strip()}")
        raise typer.Exit(1) from None
    doc_path = lint.listing_document(root)
    doc = root / doc_path
    return [
        *(
            finding
            for workflow in facts
            for finding in workflowrules.check_workflow(
                workflow,
                uses_uv=(root / "uv.lock").is_file(),
            )
        ),
        *workflowrules.check_shared_workflows(
            facts,
            uses_uv=(root / "uv.lock").is_file(),
            locks_mise=(root / "mise.lock").is_file(),
        ),
        *workflowrules.check_listing(
            workflows,
            doc_path,
            doc.read_text(encoding="utf-8") if doc.is_file() else None,
        ),
    ]


_FINDING_MESSAGES: dict[workflowrules.WorkflowRule, str] = {
    workflowrules.WorkflowRule.WORKFLOW_NAME: (
        "name: is {subject!r}; name the workflow after its file: name: {expected}"
    ),
    workflowrules.WorkflowRule.WORKFLOW_DESCRIPTION: (
        "no description: add a comment right after name: saying what it does"
    ),
    workflowrules.WorkflowRule.WORKFLOW_UNLISTED: (
        "not listed in the {section} section of {expected}"
    ),
    workflowrules.WorkflowRule.LISTED_WORKFLOW_MISSING: (
        "{subject} is listed, but {workflows_dir} has no such workflow"
    ),
    workflowrules.WorkflowRule.CI_SECTION_MISSING: (
        "no {section} section listing the workflows"
    ),
    workflowrules.WorkflowRule.MANUAL_DISPATCH: (
        "no {subject} trigger: add it, so the workflow can be run on demand"
    ),
    workflowrules.WorkflowRule.DISPATCH_HINT: (
        "no comment saying how to run it by hand: "
        "add `# {expected} --ref <branch>` above workflow_dispatch"
    ),
    workflowrules.WorkflowRule.JOB_NAME: (
        "job {subject!r} runs ci-{expected}: name it {expected!r}"
    ),
    workflowrules.WorkflowRule.ONE_CI_TASK: (
        "job {subject!r} runs several ci-* tasks ({expected}): "
        "run one, which chains the others"
    ),
    workflowrules.WorkflowRule.MISE_VERSION_PIN: (
        "pin the mise version in a version: line right under `{marker}`"
    ),
    workflowrules.WorkflowRule.MISE_INSTALL_ENV: (
        "install: false without env: false: add env: false"
    ),
    workflowrules.WorkflowRule.CONCURRENCY_MAIN: (
        "concurrency group {subject!r} cancels runs on main: give each commit on "
        "main its own group, keyed by its SHA"
    ),
    workflowrules.WorkflowRule.REUSABLE_CONCURRENCY: (
        "a reusable workflow sets concurrency: move it to each caller"
    ),
    workflowrules.WorkflowRule.VERSION_INPUT: (
        "pass the mise version as an input named {expected!r}, not {subject!r}"
    ),
    workflowrules.WorkflowRule.UV_LOCKED: (
        "runs a ci-* task without UV_LOCKED: 1 in its env, so a stale uv.lock is "
        "re-resolved instead of failing"
    ),
    workflowrules.WorkflowRule.RELEASE_QUEUE: (
        "releases, so a cancelled run leaves what no run can redo; queue it instead,"
        " with concurrency {expected} (group now {subject!r})"
    ),
    workflowrules.WorkflowRule.RELEASE_DRY_RUN: (
        "cuts a release by hand, so offer a boolean `dry-run` input on"
        " workflow_dispatch and pass it on as `${{{{ inputs.dry-run == true }}}}`"
        " (the input is {subject}; workflows.md › Offer a dry run on every workflow"
        " that cuts a release)"
    ),
    workflowrules.WorkflowRule.TRUSTED_PUBLISHING: (
        "publish to PyPI through trusted publishing: no {subject!r} input, and"
        " id-token: write on the job (pypi-publishing.md)"
    ),
    workflowrules.WorkflowRule.RELEASE_CHECKOUT: (
        "the publishing job's checkout needs {subject}: {expected}, or it builds"
        " something other than the tagged version (pypi-publishing.md)"
    ),
    workflowrules.WorkflowRule.SHARED_WORKFLOW_TAG: (
        "the comment after the shared workflow's SHA is {subject!r}; name the plain"
        " release tag, {expected} (shared-workflows.md)"
    ),
    workflowrules.WorkflowRule.SHARED_WORKFLOW_USED: (
        "call iglootools/common's {subject} rather than doing without or copying it"
        " (shared-workflows.md)"
    ),
    workflowrules.WorkflowRule.DEPENDENCY_SUBMISSION: (
        "calls the dependency graph submission without {subject} (shared-workflows.md)"
    ),
    workflowrules.WorkflowRule.PATH_FILTER: (
        "runs the checks, but its {subject} trigger sets {expected}: a change the"
        " filter leaves out skips every check, so drop it (workflows.md)"
    ),
    workflowrules.WorkflowRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no known rule, or gives no reason"
    ),
}


def format_finding(finding: workflowrules.WorkflowFinding, root: Path) -> str:
    """Return the line reporting *finding*, as `path:line: message [rule]`."""
    message = _FINDING_MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
        section=workflowrules.CI_SECTION,
        workflows_dir=lint.WORKFLOWS_DIR,
        marker=workflowrules.MISE_VERSION_MARKER,
    )
    location = f"{relative_path(root / finding.path, root)}:{finding.line}"
    return f"{location}: {message} [{kebab(finding.rule)}]"
