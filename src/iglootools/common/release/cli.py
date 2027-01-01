"""The `iglootools common release cut` command."""

import time
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, invocation, version_or_exit
from iglootools.common.release import bumping, output, plan, releasing, tagging
from iglootools.commonpins import commonreleases
from iglootools.foundation import rules
from iglootools.foundation.versions import Version
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.services.github.client import GitHub, GitHubError, Repository
from iglootools.services.github.cliwiring.session import github_session
from iglootools.tools.git.local import GitStepError

app = typer.Typer(help="Cut a release of common.", no_args_is_help=True)

VERSION_ARGUMENT = typer.Argument(help="The release, as X.Y.Z.")


@app.command("cut", epilog=rules_epilog(rules.RELEASING_COMMON, rules.ADOPT_COMMON))
def cut(
    ctx: typer.Context,
    version: Annotated[str, VERSION_ARGUMENT],
    *,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Cut a release of iglootools/common: bump, merge once green, tag both ways.

    Opens a pull request bumping .claude-plugin/plugin.json, merges it once every check
    has passed, then tags the merge commit with `claude plugin tag` (iglootools--vX.Y.Z)
    and the plain vX.Y.Z projects pin by, and checks both name the same commit.

    Runs from any checkout of common, which it never switches: the bump and the tags are
    made in temporary worktrees started from GitHub's default branch, so it works while
    another worktree holds that branch. Afterwards, the checkout's default branch is
    fast-forwarded where that is safe.

    Plans from what GitHub already has: a release that stopped half way is resumed,
    from the bump's open pull request or from the tags left to make, and one that is
    complete changes nothing. A bump closed without merging, and tags that disagree
    with plugin.json, are refused.
    """
    ensure(ctx, requirements.COMMON)
    root = invocation(ctx).root
    repository, github = github_session(ctx, None)
    if repository != commonreleases.COMMON:
        warn(
            f"Releases are cut in {commonreleases.COMMON.slug}, not {repository.slug}.",
        )
        raise typer.Exit(2)
    asked = version_or_exit(version)
    found = _release_plan_or_exit(github, repository, asked)
    if not found.stages:
        said = output.format_release_plan(found)
        say(f"{said[0].upper()}{said[1:]}: nothing to do.")
        return
    if dry_run:
        for line in output.format_release_steps(found):
            say(f"[dry-run] {line}")
        return
    try:
        outcome = releasing.release(
            root,
            github,
            repository,
            asked,
            found,
            report=lambda event: say(output.format_release_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
        )
    except (
        GitHubError,
        GitStepError,
        bumping.VersionFieldError,
        releasing.WrongRepositoryError,
        tagging.TagMismatchError,
    ) as error:
        warn(f"{repository.slug}: {output.format_release_failure(error)}")
        raise typer.Exit(1) from None
    where = f"#{outcome.pull_number}" if outcome.pull_number is not None else ""
    if not outcome.released:
        said = output.format_release_outcome(outcome, asked)
        warn(f"{repository.slug}{where}: not released, {said}.")
        raise typer.Exit(1)
    say(f"{repository.slug}{where}: {output.format_release_outcome(outcome, asked)}.")


def _release_plan_or_exit(
    github: GitHub,
    repository: Repository,
    version: Version,
) -> plan.Plan:
    """Return the release's plan, or exit when it cannot be read or must not go on."""
    try:
        found = plan.plan_from_github(github, version)
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None
    if found.refused:
        said = output.format_release_plan(found)
        warn(f"{said[0].upper()}{said[1:]}.")
        raise typer.Exit(1)
    return found
