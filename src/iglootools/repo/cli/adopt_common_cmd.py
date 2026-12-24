"""The `iglootools repo adopt-common` command."""

import os
import time
from typing import Annotated

import typer

from iglootools import pins, rules
from iglootools.adoption import (
    adopt as adoption,
    cli as adoption_cli,
    output as adoption_output,
)
from iglootools.claude import plugin
from iglootools.cliwiring import (
    REPO_OPTION,
    Mark,
    ensure,
    github_session,
    invocation,
    marked,
    rules_epilog,
    say,
    warn,
)
from iglootools.git.local import GitStepError
from iglootools.github.client import GitHubError
from iglootools.preflight import requirements
from iglootools.repo.cli.app import app
from iglootools.workspace import run as workspace_run


@app.command("adopt-common", epilog=rules_epilog(rules.ADOPT_COMMON))
def adopt_common_cmd(
    ctx: typer.Context,
    version: Annotated[str | None, adoption_cli.ADOPTED_VERSION_ARGUMENT] = None,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    no_merge: Annotated[
        bool,
        typer.Option("--no-merge", help="Open the pull request, do not merge it."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Show the pins that would move."),
    ] = False,
    skip_plugin: Annotated[bool, adoption_cli.SKIP_PLUGIN_OPTION] = False,
    latest: Annotated[bool, adoption_cli.LATEST_OPTION] = False,
    keep_worktree: Annotated[bool, adoption_cli.KEEP_WORKTREE_OPTION] = False,
    skip_fast_forward: Annotated[bool, adoption_cli.SKIP_FAST_FORWARD_OPTION] = False,
) -> None:
    """
    Move every pin on iglootools/common to a release, through a pull request.

    Moves the reusable workflows (to the release's commit), the iglootools command and
    the Renovate presets, makes the corrections lint-setup --fix makes, writes the
    workflows and mise tasks the release generates, regenerates the lock files, and runs
    the project's gen and fmt tasks, in a temporary worktree started from GitHub's
    default branch: the checkout is left as it is, whatever branch it is on and whatever
    changes it has. Then opens a pull request and merges it once every check has passed,
    as merge-when-green does, and fast-forwards the checkout's default branch where that
    is safe. Once the project is on the release, it updates the Claude Code plugin
    installed for it, when its .claude/settings.json enables the plugin. Safe to run
    again: it picks up from the pull request or branch an earlier run left, and does
    nothing once the release is in place. To finish the branch by hand, pass --no-merge
    and check the branch out in any worktree.
    """
    ensure(ctx, requirements.COMMON)
    workplace = adoption.Workplace(
        keep_worktree=keep_worktree,
        skip_fast_forward=skip_fast_forward,
    )
    root = invocation(ctx).root
    repository, github = github_session(ctx, repo)
    version = adoption_cli.adopted_version_or_exit(github, version, latest=latest)
    try:
        sha = pins.tag_commit(github, version)
        if dry_run:
            found = adoption.plan(root, version, sha)
            for line in adoption_output.format_adopt_preview(
                adoption.preview(
                    root,
                    github,
                    repository,
                    found,
                    merge_it=not no_merge,
                    update_plugin=not skip_plugin and plugin.is_enabled(root),
                    workplace=workplace,
                ),
            ):
                say(f"[dry-run] {line}")
            return
        outcome = adoption.adopt(
            root,
            github,
            repository,
            version,
            sha,
            merge_it=not no_merge,
            report=lambda event: say(adoption_output.format_adopt_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
            run_task=workspace_run.captured(
                workspace_run.child_environment(os.environ),
            ),
            workplace=workplace,
        )
    except (
        GitHubError,
        GitStepError,
        plugin.PluginError,
        adoption.KeptWorktreeError,
    ) as error:
        detail = adoption_output.format_adopt_failure(error)
        warn(marked(Mark.FAILED, f"{repository.slug}: {detail}"))
        raise typer.Exit(1) from None
    where = f"#{outcome.pull_number}" if outcome.pull_number is not None else ""
    if not outcome.succeeded:
        warn(
            marked(
                Mark.FAILED,
                f"{repository.slug}{where}: not merged, "
                f"{adoption_output.format_adopt_outcome(outcome)}.",
            ),
        )
        raise typer.Exit(1)
    said = adoption_output.format_adopt_outcome(outcome)
    say(marked(Mark.OK, f"{repository.slug}{where}: {said}."))
    on_release = [(repository.name, root)] if outcome.on_release else []
    if not skip_plugin and not adoption_cli.update_plugins(on_release, version):
        raise typer.Exit(1)
