"""
The `iglootools github` commands: merging, pruning, linting and workflow steps.

Also what `repo github-settings` and `workspace github-settings` share: printing the
settings each repository was found with, and applying the fixes.
"""

import json
import os
import shutil
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools.cliwiring import (
    Mark,
    OutputFormat,
    display_path,
    emit,
    ensure,
    invocation,
    marked,
    say,
    warn,
)
from iglootools.github import (
    linkreport,
    lint,
    local,
    merge,
    prune,
    releasetag,
    settings,
    workflowfacts,
    workflowrules,
    worktree,
)
from iglootools.github.actions import AnnotationLevel, append_outputs, format_annotation
from iglootools.github.client import (
    GitHub,
    GitHubError,
    Repository,
    origin_repository,
    parse_slug,
    resolve_token,
)
from iglootools.preflight import requirements

app = typer.Typer(
    help="Work with the project's GitHub repository.",
    no_args_is_help=True,
)

REPO_OPTION = typer.Option(
    "--repo",
    help="owner/name of the repository; default: the origin remote.",
)

AUDIT_OPTION = typer.Option(
    "--audit",
    help=(
        "Print the gh commands that would apply the fixes, to read or run yourself;"
        " implies --dry-run."
    ),
)


def _repository(ctx: typer.Context, slug: str | None) -> Repository:
    if slug is not None:
        match parse_slug(slug):
            case None:
                warn(f"--repo takes owner/name, not {slug!r}.")
                raise typer.Exit(2)
            case repository:
                return repository
    try:
        return origin_repository(invocation(ctx).root)
    except GitHubError as error:
        warn(f"{error.detail}.")
        raise typer.Exit(2) from None


def _preview_merge(
    github: GitHub,
    repository: Repository,
    pr: int,
    *,
    delete_branch: bool,
) -> None:
    try:
        found = merge.preview(github, repository, pr)
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    for line in merge.describe(found, delete_branch=delete_branch):
        say(f"[dry-run] {repository.slug}#{pr}: {line}")
    if found.verdict.action == merge.Action.REFUSE:
        raise typer.Exit(1)


def _is_origin(ctx: typer.Context, repository: Repository) -> bool:
    """Whether the checkout under --root is a clone of *repository*."""
    try:
        return origin_repository(invocation(ctx).root) == repository
    except GitHubError:
        return False


def github_session(ctx: typer.Context, slug: str | None) -> tuple[Repository, GitHub]:
    """
    Return the repository to work on and an authenticated client.

    Exits 2, saying why, when either cannot be had.
    """
    return _repository(ctx, slug), github_client(ctx)


def github_client(ctx: typer.Context) -> GitHub:
    """Return a GitHub client with the user's token; exit 2 when there is none."""
    try:
        return GitHub(resolve_token(invocation(ctx).root, environ=os.environ))
    except GitHubError as error:
        warn(f"No GitHub token: {error.detail}.")
        raise typer.Exit(2) from None


@app.command("merge-when-green")
def merge_when_green(
    ctx: typer.Context,
    pr: Annotated[int, typer.Argument(help="Number of the pull request.", min=1)],
    repo: Annotated[str | None, REPO_OPTION] = None,
    timeout: Annotated[
        int,
        typer.Option(help="Give up after this many seconds.", min=1),
    ] = 1800,
    *,
    keep_branch: Annotated[
        bool,
        typer.Option("--keep-branch", help="Do not delete the branch."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Say what it would do, and stop."),
    ] = False,
) -> None:
    """
    Merge a pull request once every check has passed, then delete its branch.

    Waits until every check on the head commit has reported, including the ones a
    ruleset requires that have not started yet. Run from a clone, it first waits for
    GitHub to report the commit last pushed from it, so a run right after a force-push
    never judges the previous head. Refuses when a check fails or GitHub blocks the
    merge for another reason. Merges with a merge commit, deletes the branch
    on GitHub, and, when the checkout has it, locally too. Run from a linked worktree
    whose base another checkout has, it detaches the worktree, fast-forwards the base
    there if safe, and prints the command that removes the worktree.
    """
    ensure(ctx, requirements.GITHUB)
    repository = _repository(ctx, repo)
    github = github_client(ctx)
    if dry_run:
        _preview_merge(github, repository, pr, delete_branch=not keep_branch)
        return
    try:
        outcome = merge.merge_when_green(
            github,
            repository,
            pr,
            sleep=time.sleep,
            now=time.monotonic,
            report=lambda event: say(f"{repository.slug}#{pr}: {event.detail}"),
            timeout=timeout,
            delete_branch=not keep_branch,
            expected_head=_pushed_head(ctx, github, repository, pr),
        )
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    if not outcome.merged:
        warn(f"{repository.slug}#{pr}: not merged, {outcome.reason}.")
        raise typer.Exit(1)
    say(f"{repository.slug}#{pr}: {outcome.reason}.")
    if outcome.branch_deleted:
        say(f"Deleted {outcome.pull.head_ref} on GitHub.")
    if outcome.branch_deleted and _is_origin(ctx, repository):
        tidy_checkout(
            invocation(ctx).root,
            outcome.pull.head_ref,
            outcome.pull.base_ref,
        )


def tidy_checkout(root: Path, branch: str, base: str) -> None:
    """
    Leave and delete the merged *branch* in the checkout at *root*, saying so.

    In a linked worktree whose *base* another checkout has, the worktree is detached
    instead, *base* is fast-forwarded where that checkout has it, if safe, and the
    command that removes the worktree is printed: it has nothing left to work on.
    """
    cleanup = local.clean_local(root, branch, base)
    match cleanup.left:
        case local.LeaveAction.SWITCHED:
            say(f"Switched to an up-to-date {base}.")
        case local.LeaveAction.DETACHED:
            say(
                f"Detached this worktree at origin/{base}:"
                f" {cleanup.base_checkout} has {base} checked out.",
            )
        case local.LeaveAction.NOT_ON_BRANCH | local.LeaveAction.FAILED:
            pass
    if cleanup.deleted:
        say(f"Deleted the local {branch}.")
    if cleanup.problem:
        warn(f"Local cleanup stopped: {cleanup.problem}")
    if cleanup.left is local.LeaveAction.DETACHED:
        said = worktree.fast_forward_where_safe(root, base)
        say(f"In {cleanup.base_checkout}: {said}.")
        top = local.git(root, "rev-parse", "--show-toplevel").strip()
        say(f"Remove this worktree with: git worktree remove {top}")


def _pushed_head(
    ctx: typer.Context,
    github: GitHub,
    repository: Repository,
    pr: int,
) -> str | None:
    """Return the commit this clone last pushed to *pr*'s branch; None from another."""
    if not _is_origin(ctx, repository):
        return None
    branch = merge.fetch_pull(github, repository, pr).head_ref
    return local.resolve_pushed_head(invocation(ctx).root, branch)


@app.command("prune-branches")
def prune_branches(
    ctx: typer.Context,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Show what would be deleted."),
    ] = False,
) -> None:
    """
    Delete every branch whose latest pull request has merged, on GitHub and locally.

    Keeps the default branch, protected branches, branches with an open pull request,
    branches whose latest pull request was closed without merging, and branches that
    never had one, such as gh-pages. Local branches are deleted with `git branch -d`, so
    one carrying commits the default branch lacks is kept and reported.

    In a clone of the repository, also removes the worktrees Claude Code's agents left
    under .claude/worktrees/, and deletes their local worktree-* branches, once origin's
    default branch has every commit in them: never one that is locked, as an agent's is
    while it runs, or that has uncommitted changes.
    """
    ensure(ctx, requirements.GITHUB)
    repository = _repository(ctx, repo)
    github = github_client(ctx)
    root = invocation(ctx).root
    on_origin = _is_origin(ctx, repository)
    locals_ = local.local_branches(root) if on_origin else []
    try:
        default_branch, branches = prune.gather(github, repository, locals_)
        # With --repo naming another repository, the checkout here is not its own.
        decisions, current = (
            _prepare_checkout(root, default_branch, branches, dry_run=dry_run)
            if on_origin
            else (prune.plan(branches, default_branch), "")
        )
        for decision in decisions:
            if not decision.delete:
                say(f"Keep {decision.branch.name}: {decision.reason}.")
                continue
            pruned = prune.delete_merged(
                github,
                repository,
                decision,
                root if on_origin else None,
                current=current,
                dry_run=dry_run,
            )
            _say_pruned(pruned.done, pruned.problems, dry_run=dry_run)
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None
    except local.GitStepError as error:
        warn(f"{repository.slug}: {error}")
        raise typer.Exit(1) from None


def _prepare_checkout(
    root: Path,
    default_branch: str,
    branches: list[prune.Branch],
    *,
    dry_run: bool,
) -> tuple[list[prune.Decision], str]:
    """
    Decide for *branches*, and ready the checkout at *root* for their deletion.

    Counts the agents' branches' work against an up-to-date origin, leaves a branch
    about to go, and removes the agents' worktrees, which would hold their branches.
    Returns the decisions and the branch the checkout is then on.
    """
    if not dry_run:
        local.git(root, "fetch", "-q", "origin", default_branch)
    counted = prune.count_local_work(root, default_branch, branches)
    decisions = prune.plan(counted, default_branch)
    current = _leave_doomed_branch(root, decisions, default_branch, dry_run=dry_run)
    worktrees = prune.prune_worktrees(root, default_branch, dry_run=dry_run)
    for decision in worktrees.decisions:
        if not decision.remove:
            on = decision.worktree.branch or "a detached HEAD"
            path = decision.worktree.path
            say(f"Keep the worktree {path} on {on}: {decision.reason}.")
    _say_pruned(worktrees.done, worktrees.problems, dry_run=dry_run)
    return decisions, current


def _say_pruned(done: list[str], problems: list[str], *, dry_run: bool) -> None:
    label = "[dry-run] " if dry_run else ""
    for line in done:
        say(f"{label}{line[0].upper()}{line[1:]}.")
    for problem in problems:
        warn(f"{problem[0].upper()}{problem[1:]}")


def _leave_doomed_branch(
    root: Path,
    decisions: list[prune.Decision],
    default_branch: str,
    *,
    dry_run: bool,
) -> str:
    """
    Switch a clean checkout off a branch about to be deleted; return its branch.

    The checkout moves to an up-to-date default branch, so the merged branch it was on
    can go too. One with changes stays, and its branch with it.
    """
    current = local.git(root, "branch", "--show-current").strip()
    doomed = {decision.branch.name for decision in decisions if decision.delete}
    if current not in doomed or local.git(root, "status", "--porcelain").strip():
        return current
    if dry_run:
        say(f"[dry-run] Would switch from {current} to {default_branch}.")
    else:
        local.sync(root, default_branch)
    return default_branch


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


@app.command("checkout-release")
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
        warn(f"{display_path(path, root)} exists but cannot be read: {error}")
        raise typer.Exit(1) from None


@app.command("link-report")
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
            f"lychee did not complete a run: {display_path(path, root)} has no "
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


_JACTIONLINT_MISSING = (
    'jactionlint not found. Pin it in mise.toml: jactionlint = "2.6.0".'
)


@app.command("lint")
def lint_cmd(ctx: typer.Context) -> None:
    """
    Lint every tracked workflow with jactionlint, then with the iglootools rules.

    Lints the .yml and .yaml files under .github/workflows/: jactionlint with the shared
    settings under the project's .github/jactionlint.yaml, shellcheck on each run:
    script, then the rules of workflows.md jactionlint has no check for, and that
    docs/continuous-integration.md lists every workflow. Fails when shellcheck is
    missing rather than skipping it, as jactionlint alone would.
    """
    root = invocation(ctx).root
    workflows = lint.workflow_files(root)
    if not workflows:
        say(f"No workflows to lint under {lint.WORKFLOWS_DIR}.")
        return
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        warn('shellcheck not found. Pin it in mise.toml: shellcheck = "0.11.0".')
        raise typer.Exit(1)
    say(f"Linting {len(workflows)} workflow(s) with jactionlint")
    status = _run_jactionlint(root, workflows, shellcheck)
    findings = _check_workflows_or_exit(root, workflows)
    for finding in findings:
        say(format_finding(finding, root))
    match (status, findings):
        case (0, []):
            pass
        case (0, _):
            raise typer.Exit(1)
        case _:
            raise typer.Exit(status)


def _run_jactionlint(root: Path, workflows: Sequence[Path], shellcheck: str) -> int:
    project_config = root / lint.PROJECT_CONFIG
    with tempfile.TemporaryDirectory() as scratch:
        config = Path(scratch, "jactionlint.yaml")
        config.write_text(
            lint.compose_config(
                lint.SHARED_CONFIG,
                project_config if project_config.is_file() else None,
            ),
            encoding="utf-8",
        )
        try:
            return lint.run_in(
                lint.jactionlint_command(workflows, shellcheck, config),
                root,
            )
        except FileNotFoundError:
            warn(_JACTIONLINT_MISSING)
            raise typer.Exit(1) from None


def _check_workflows_or_exit(
    root: Path,
    workflows: Sequence[Path],
) -> list[workflowrules.WorkflowFinding]:
    try:
        facts = workflowfacts.load_workflows(root, workflows)
    except FileNotFoundError:
        warn(_JACTIONLINT_MISSING)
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
            for finding in workflowrules.check_workflow(workflow)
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
    location = f"{display_path(root / finding.path, root)}:{finding.line}"
    return f"{location}: {message} [{finding.rule}]"


SETTINGS_GUIDELINE = (
    "https://github.com/iglootools/common/blob/main/guidelines/project-setup/"
    "repository.md#apply-the-shared-github-settings-with-iglootools"
)
"""Where each shared setting is explained, linked from the command's output."""

_SETTING_LABELS = {
    settings.SettingKind.MAIN_RULESET: "default branch ruleset",
    settings.SettingKind.RELEASE_TAG_RULESET: "release tag ruleset",
    settings.SettingKind.VULNERABILITY_ALERTS: "Dependabot alerts",
    settings.SettingKind.SECURITY_UPDATES: "Dependabot security updates",
    settings.SettingKind.PRIVATE_VULNERABILITY_REPORTING: (
        "private vulnerability reporting"
    ),
    settings.SettingKind.WORKFLOW_TOKEN: "read-only workflow token",
    settings.SettingKind.RENOVATE_LOCK_SECRETS: "Renovate lock secrets",
}

_UNAVAILABLE_REASONS = {
    settings.SettingKind.MAIN_RULESET: "a private repository on the free plan",
    settings.SettingKind.RELEASE_TAG_RULESET: "a private repository on the free plan",
    settings.SettingKind.PRIVATE_VULNERABILITY_REPORTING: "a private repository",
}

_ORGANIZATION_LABELS = {
    settings.OrganizationCheckKind.RENOVATE_APP: "Renovate app",
    settings.OrganizationCheckKind.LOCK_APP: f"{settings.LOCK_APP} app",
}


def format_setting(check: settings.SettingCheck, *, dry_run: bool) -> Text:
    """Return one setting's line, marked by how it compares with the shared one."""
    label = _SETTING_LABELS[check.kind]
    match check.state:
        case settings.SettingState.OK:
            return marked(Mark.OK, label, indent=1)
        case settings.SettingState.NOT_USED:
            return marked(Mark.SKIPPED, f"{label}: not used here", indent=1)
        case settings.SettingState.UNAVAILABLE:
            reason = _UNAVAILABLE_REASONS.get(check.kind, "this repository")
            return marked(Mark.SKIPPED, f"{label}: unavailable on {reason}", indent=1)
        case settings.SettingState.DRIFT if not check.fix:
            missing = ", ".join(check.differences)
            return marked(
                Mark.FAILED,
                f"{label}: missing {missing}; set by hand",
                indent=1,
            )
        case settings.SettingState.DRIFT:
            would = "[dry-run] Would set" if dry_run else "Setting"
            differs = ", ".join(check.differences)
            return marked(Mark.WARNING, f"{label} ({differs}): {would} it", indent=1)


def format_unprotected(check: settings.SettingCheck, *, dry_run: bool) -> Text:
    """Return the warning that setting *check* stops protecting some refs."""
    refs = ", ".join(check.unprotected)
    stops = "would stop" if dry_run else "stops"
    return marked(
        Mark.WARNING,
        f"{_SETTING_LABELS[check.kind]} {stops} protecting {refs}: the settings are"
        f" read from the default branch, so merge a change to them before applying it",
        indent=2,
    )


def print_settings(
    reviewed: Sequence[settings.RepositorySettings],
    organization: Sequence[settings.OrganizationCheck],
    *,
    dry_run: bool,
) -> None:
    """Print each repository's settings, then the organization's checks."""
    for found in reviewed:
        name = found.repository.name
        if found.problem:
            say(marked(Mark.FAILED, f"{name}: not read, {found.problem}"))
            continue
        mark = Mark.OK if found.in_place else Mark.FAILED
        say(marked(mark, name))
        for check in found.checks:
            say(format_setting(check, dry_run=dry_run))
            if check.unprotected:
                say(format_unprotected(check, dry_run=dry_run))
    say(
        marked(
            Mark.OK if all(c.passed for c in organization) else Mark.FAILED,
            "organization",
        ),
    )
    for check in organization:
        label = _ORGANIZATION_LABELS[check.kind]
        match check:
            case settings.OrganizationCheck(passed=True):
                say(marked(Mark.OK, f"{label} on every repository", indent=1))
            case settings.OrganizationCheck(error=error) if error:
                say(marked(Mark.FAILED, f"{label}: not read, {error}", indent=1))
            case _:
                where = ", ".join(check.wrong)
                say(
                    marked(
                        Mark.FAILED,
                        f"{label}: {where}, not every repository",
                        indent=1,
                    ),
                )
    say(f"What each setting is for: {SETTINGS_GUIDELINE}")


def settings_json(
    reviewed: Sequence[settings.RepositorySettings],
    organization: Sequence[settings.OrganizationCheck],
    *,
    dry_run: bool,
    failures: dict[str, str],
) -> str:
    """Return the settings found, and each repository's failure to apply, as JSON."""
    return json.dumps(
        {
            "dry_run": dry_run,
            "repositories": [
                {
                    "repository": found.repository.name,
                    "problem": found.problem,
                    "in_place": found.in_place,
                    "apply_failure": failures.get(found.repository.name, ""),
                    "settings": [
                        {
                            "setting": str(check.kind),
                            "state": str(check.state),
                            "differences": list(check.differences),
                            "unprotected": list(check.unprotected),
                            "fix": [
                                {
                                    "method": request.method,
                                    "path": request.path,
                                    "gh": settings.gh_command(request),
                                }
                                for request in check.fix
                            ],
                        }
                        for check in found.checks
                    ],
                }
                for found in reviewed
            ],
            "organization": [
                {
                    "check": str(check.kind),
                    "passed": check.passed,
                    "wrong": list(check.wrong),
                    "error": check.error,
                }
                for check in organization
            ],
        },
        indent=2,
    )


def print_audit(reviewed: Sequence[settings.RepositorySettings]) -> None:
    """
    Print, as a shell script, the gh commands that would apply every repository's fixes.

    Each runs as its own `gh api`, in the order applying sends them, under a comment
    naming the repository and the setting, and the refs a fix stops protecting.
    """
    fixes = [(found, check) for found in reviewed for check in found.fixes]
    if not fixes:
        say("Nothing to apply: no gh command to run.")
        return
    say("")
    say("# The gh commands that apply the fixes, in order; each sets a setting.")
    for found, check in fixes:
        say(f"# {found.repository.name}: {_SETTING_LABELS[check.kind]}")
        if check.unprotected:
            say(f"# Stops protecting {', '.join(check.unprotected)}.")
        for request in check.fix:
            say(settings.gh_command(request))


def apply_settings(
    github: GitHub,
    reviewed: Sequence[settings.RepositorySettings],
) -> dict[str, str]:
    """
    Apply each repository's fixes, one repository after the other.

    Return the repositories whose fixes GitHub refused, by name, with why. Applying
    again finishes one that failed partway: every fix sets a setting outright.
    """
    failures: dict[str, str] = {}
    for found in reviewed:
        if not found.fixes:
            continue
        try:
            settings.apply_fixes(github, found.fixes)
        except GitHubError as error:
            failures[found.repository.name] = error.detail
            warn(marked(Mark.FAILED, f"{found.repository.name}: {error.detail}"))
            continue
        changed = ", ".join(_SETTING_LABELS[check.kind] for check in found.fixes)
        say(marked(Mark.OK, f"{found.repository.name}: set {changed}"))
    return failures


def finish_settings(
    reviewed: Sequence[settings.RepositorySettings],
    organization: Sequence[settings.OrganizationCheck],
    *,
    dry_run: bool,
    output: OutputFormat,
    file: Path | None,
    github: GitHub,
    audit: bool = False,
) -> bool:
    """
    Print the settings found, apply the fixes unless *dry_run*, and tell if all is well.

    *audit* prints the gh commands the fixes are instead of applying them, as
    *dry_run* does; JSON output carries them either way.

    Changes nothing when a repository could not be read, so a run either covers every
    repository or none. All is well when nothing was left to fix: nothing drifted under
    *dry_run*, and otherwise every fix applied and no setting waits to be set by hand.
    """
    as_json = output is OutputFormat.JSON
    dry_run = dry_run or audit
    if not as_json:
        print_settings(reviewed, organization, dry_run=dry_run)
        if audit:
            print_audit(reviewed)
    unread = [found for found in reviewed if found.problem]
    if unread and not dry_run:
        warn("Changing nothing: every repository must be read first.")
    failures = apply_settings(github, reviewed) if not dry_run and not unread else {}
    if as_json:
        emit(
            settings_json(reviewed, organization, dry_run=dry_run, failures=failures),
            file,
        )
    by_hand = any(
        check.state is settings.SettingState.DRIFT and not check.fix
        for found in reviewed
        for check in found.checks
    )
    drifted = any(found.fixes for found in reviewed)
    return (
        not unread
        and not failures
        and not by_hand
        and not (dry_run and drifted)
        and all(check.passed for check in organization)
    )
