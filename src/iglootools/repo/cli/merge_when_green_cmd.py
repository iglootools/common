"""The `iglootools repo merge-when-green` command, and tidying the checkout after."""

import time
from pathlib import Path
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, invocation
from iglootools.git import local, output, tidying, worktree
from iglootools.github.client import GitHub, GitHubError, Repository, origin_repository
from iglootools.github.cliwiring.session import REPO_OPTION, github_session
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.pullrequests import merge, output as pullrequests_output
from iglootools.repo.cli.app import app
from iglootools.versions import CommitSha


@app.command(
    "merge-when-green",
    epilog=rules_epilog(rules.MERGE_WHEN_GREEN, rules.MERGE_COMMIT),
)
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
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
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
                f"{repository.slug}#{pr}: {pullrequests_output.format_event(event)}",
            ),
            timeout=timeout,
            delete_branch=not keep_branch,
            expected_head=_pushed_head(ctx, github, repository, pr),
        )
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    if not outcome.merged:
        said = pullrequests_output.format_merge_outcome(outcome)
        warn(f"{repository.slug}#{pr}: not merged, {said}.")
        raise typer.Exit(1)
    say(f"{repository.slug}#{pr}: {pullrequests_output.format_merge_outcome(outcome)}.")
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
    for line in pullrequests_output.format_merge_preview(found):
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
    cleanup = tidying.clean_local(root, branch, base)
    match cleanup.left:
        case tidying.LeaveAction.SWITCHED:
            say(f"Switched to an up-to-date {base}.")
        case tidying.LeaveAction.DETACHED:
            say(
                f"Detached this worktree at origin/{base}:"
                f" {cleanup.base_checkout} has {base} checked out.",
            )
        case tidying.LeaveAction.NOT_ON_BRANCH | tidying.LeaveAction.FAILED:
            pass
    if cleanup.deleted:
        say(f"Deleted the local {branch}.")
    if cleanup.stderr:
        warn(f"Local cleanup stopped: {cleanup.stderr}")
    if cleanup.left is tidying.LeaveAction.DETACHED:
        said = output.format_fast_forward(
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
) -> CommitSha | None:
    """Return the commit this clone last pushed to *pr*'s branch; None from another."""
    if not _is_origin(ctx, repository):
        return None
    branch = merge.fetch_pull(github, repository, pr).head_ref
    return local.resolve_pushed_head(invocation(ctx).root, branch)
