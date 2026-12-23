"""
The `iglootools repo` commands: work on the repository checked out at --root.

Each is the one-repository form of a workspace command, on the same core and options:
`repo adopt-common` of `workspace adopt-common`, `repo sync` of `workspace sync`, and
likewise status, renovate, run, prune-branches and github-settings. The workspace
commands run them on every repository of the organization at once. `merge-when-green`
has no workspace form: it merges one pull request, then tidies this checkout; nor has
`lint-commits`, which checks the branch checked out.
"""

import dataclasses
import json
import os
import time
from pathlib import Path
from typing import Annotated

import typer

from iglootools.claude import plugins
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    REPO_OPTION,
    Mark,
    OutputFormat,
    emit,
    ensure,
    github_session,
    invocation,
    marked,
    say,
    spinning,
    warn,
)
from iglootools.dependencies import cli as dependencies_cli
from iglootools.git import local, worktree
from iglootools.github import (
    cli as github_cli,
    merge,
    output as github_output,
    settings,
)
from iglootools.github.client import GitHub, GitHubError, Repository, origin_repository
from iglootools.preflight import requirements
from iglootools.repo.cli import (
    adopt_common_cmd as adopt_common_cmd,
    composed as composed,
    lint_commits_cmd as lint_commits_cmd,
    lint_common_pins_cmd as lint_common_pins_cmd,
    lint_setup_cmd as lint_setup_cmd,
    lock_cmd as lock_cmd,
    preflight_quick_cmd as preflight_quick_cmd,
)
from iglootools.repo.cli.app import app
from iglootools.repo.cli.repository import this_repository
from iglootools.workspace import (
    clone,
    run as workspace_run,
    status,
    sync,
    toolchain,
)
from iglootools.workspace.cli import (
    options as workspace_options,
    prune_branches_cmd as workspace_prune,
    status_cmd as workspace_status,
    sync_cmd as workspace_sync,
)


@app.command("sync")
def sync_cmd(
    ctx: typer.Context,
    *,
    skip_plugins: Annotated[bool, workspace_options.SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, workspace_options.SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, workspace_options.FORCE_OPTION] = False,
    verbose: Annotated[bool, workspace_options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
) -> None:
    """
    Bring this checkout in line with GitHub, as workspace sync does for every one.

    Fetches, then switches to the default branch from any branch, warning when the
    branch it leaves has not merged, which is kept; leaves a checkout with uncommitted
    changes where it is, unless --force, which stashes them first and says how to get
    them back; fast-forwards it where safe and checks it matches origin's; deletes
    every branch whose latest pull request merged, on GitHub and locally; runs mise
    install and mise deps install, so its tools and dependencies match what it now pins
    (--skip-install leaves them); and installs or updates the Claude Code plugins the
    project enables.
    Marks the repository, with its warnings and problems; with --verbose, also what was
    done, the branches kept and the other worktrees. Fails if there was any problem.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    github, repository, root = this_repository(ctx)
    with spinning(f"Syncing {repository.name}"):
        fetched = None if dry_run else clone.fetch_origin(root)
        synced = (
            []
            if fetched
            else [
                sync.sync_one(
                    root,
                    repository,
                    github,
                    force=force,
                    dry_run=dry_run,
                    install=not skip_install,
                    tools=workspace_run.captured(
                        workspace_run.child_environment(os.environ),
                    ),
                ),
            ]
        )
    cloned = [
        clone.CloneResult(
            repository.name,
            clone.CloneAction.FAILED if fetched else clone.CloneAction.FETCHED,
            fetched,
        ),
    ]
    plugin_sync = (
        plugins.PluginSync([], [])
        if skip_plugins
        else workspace_sync.bring_plugins_up_to_date(
            [(repository.name, root)],
            root,
            dry_run=dry_run,
        )
    )
    if not workspace_sync.print_sync(
        toolchain.SetupResult(),
        cloned,
        synced,
        plugin_sync,
        verbose=verbose,
        dry_run=dry_run,
    ):
        raise typer.Exit(1)


@app.command("status")
def status_cmd(
    ctx: typer.Context,
    *,
    fetch: Annotated[bool, workspace_options.FETCH_OPTION] = True,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Show where this repository stands, as workspace status does for every one.

    The branch the checkout is on, its uncommitted changes, its default branch's
    commits ahead of and behind origin's, its other local branches and worktrees, and
    its open pull requests, Renovate's among them. Changes nothing but fetched refs.
    Fails if the status could not be read.
    """
    github, repository, root = this_repository(ctx)
    with spinning(f"Reading the status of {repository.name}"):
        found = status.read_status(root, repository, github, fetch=fetch)
    match output:
        case OutputFormat.JSON:
            emit(json.dumps(dataclasses.asdict(found), indent=2), file)
        case OutputFormat.HUMAN:
            workspace_status.print_status([found], file)
    if found.problem:
        raise typer.Exit(1)


@app.command("renovate")
def renovate_cmd(
    ctx: typer.Context,
    *,
    merge_them: Annotated[bool, dependencies_cli.MERGE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List this repository's open Renovate and Dependabot pull requests, and merge them.

    As workspace renovate does for every repository: each comes with the
    dependencies it updates and what merge-when-green would do next, and --merge
    merges every one it would not refuse, once its checks pass, one after the other.
    Fails if one could not be read, or was not merged.
    """
    github, repository, _ = this_repository(ctx)
    with spinning(
        f"Reading the Renovate and Dependabot pull requests of {repository.name}",
    ):
        pulls, problem = dependencies_cli.renovate_pulls(github, repository)
    match output:
        case OutputFormat.JSON:
            emit(
                json.dumps([dependencies_cli.pull_json(p) for p in pulls], indent=2),
                file,
            )
        case OutputFormat.HUMAN:
            dependencies_cli.print_pulls(pulls, file)
    for line in [
        problem,
        *(f"#{p.number}: {p.error.detail}" for p in pulls if p.error),
    ]:
        if line:
            warn(marked(Mark.FAILED, line))
    merged = (
        dependencies_cli.merge_pulls(github, pulls, dry_run=dry_run)
        if merge_them
        else True
    )
    if problem or any(p.error for p in pulls) or not merged:
        raise typer.Exit(1)


@app.command("github-settings")
def github_settings_cmd(
    ctx: typer.Context,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
    audit: Annotated[bool, github_cli.AUDIT_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Apply the GitHub settings every iglootools repository shares, to this one.

    The default branch and release tag rulesets, Dependabot alerts and security
    updates, private vulnerability reporting and a read-only workflow token, set where
    they differ; and checks, without changing them, the Renovate lock secrets and the
    organization's Renovate apps. What differs between repositories is read from the
    default branch: the jobs preflight.yml requires, and the release tag prefixes in
    pyproject.toml's [tool.iglootools.github]. Needs admin on the repository. With
    --dry-run, changes nothing and fails if anything differs, which makes it the check
    that the settings are in place. --audit also prints the gh commands that would
    apply the fixes, for applying them yourself.
    """
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    with spinning(f"Reading the GitHub settings of {repository.name}"):
        reviewed = [settings.review(github, repository)]
        organization = settings.check_organization(github, repository.owner)
    if not github_cli.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=github,
    ):
        raise typer.Exit(1)


@app.command("prune-branches")
def prune_branches_cmd(
    ctx: typer.Context,
    *,
    verbose: Annotated[bool, workspace_options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
) -> None:
    """
    Delete every merged branch of this repository, on GitHub and locally.

    As workspace prune-branches does for every one, and sync does without moving the
    default branch: fetches, leaves a clean checkout on a merged branch for the default
    branch, removes the worktrees Claude Code's agents left with nothing unmerged, and
    deletes every branch whose latest pull request merged. Keeps the default branch,
    protected branches, branches with an open pull request, branches whose latest pull
    request was closed without merging, branches that never had one, such as gh-pages,
    and a local branch with commits the default branch lacks. Marks the repository,
    with its warnings and problems; with --verbose, also what was deleted and the
    branches kept. Fails if there was any problem.
    """
    github, repository, root = this_repository(ctx)
    with spinning(f"Pruning {repository.name}"):
        pruned = workspace_prune.prune_checkout(
            root,
            repository,
            github,
            dry_run=dry_run,
        )
    if not workspace_sync.print_sync(
        toolchain.SetupResult(),
        [],
        [pruned],
        plugins.PluginSync([], []),
        verbose=verbose,
        dry_run=dry_run,
        did="pruned",
    ):
        raise typer.Exit(1)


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
    repository, github = github_session(ctx, repo)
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
            report=lambda event: say(
                f"{repository.slug}#{pr}: {github_output.format_event(event)}",
            ),
            timeout=timeout,
            delete_branch=not keep_branch,
            expected_head=_pushed_head(ctx, github, repository, pr),
        )
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    if not outcome.merged:
        said = github_output.format_merge_outcome(outcome)
        warn(f"{repository.slug}#{pr}: not merged, {said}.")
        raise typer.Exit(1)
    say(f"{repository.slug}#{pr}: {github_output.format_merge_outcome(outcome)}.")
    if outcome.branch_deleted:
        say(f"Deleted {outcome.pull.head_ref} on GitHub.")
    if outcome.branch_deleted and _is_origin(ctx, repository):
        tidy_checkout(
            invocation(ctx).root,
            outcome.pull.head_ref,
            outcome.pull.base_ref,
        )


def _preview_merge(
    github: GitHub,
    repository: Repository,
    pr: int,
    *,
    delete_branch: bool,
) -> None:
    try:
        found = merge.preview(github, repository, pr, delete_branch=delete_branch)
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    for line in github_output.format_merge_preview(found):
        say(f"[dry-run] {repository.slug}#{pr}: {line}")
    if found.verdict.action == merge.Action.REFUSE:
        raise typer.Exit(1)


def _is_origin(ctx: typer.Context, repository: Repository) -> bool:
    """Whether the checkout under --root is a clone of *repository*."""
    try:
        return origin_repository(invocation(ctx).root) == repository
    except GitHubError:
        return False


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
    if cleanup.stderr:
        warn(f"Local cleanup stopped: {cleanup.stderr}")
    if cleanup.left is local.LeaveAction.DETACHED:
        said = github_output.format_fast_forward(
            base,
            worktree.fast_forward_where_safe(root, base),
        )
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
