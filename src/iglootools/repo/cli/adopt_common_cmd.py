"""The `iglootools repo adopt-common` command."""

import time
from typing import Annotated

import typer

from iglootools import pins, rules
from iglootools.adoption import (
    adopt as adoption,
    cliwiring as adoption_wiring,
    outcome as adoption_outcome,
    output as adoption_output,
    planning,
    preview,
)
from iglootools.claude import plugin
from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, invocation, tool_runner
from iglootools.git.local import GitStepError
from iglootools.github.client import GitHubError
from iglootools.github.cliwiring.session import REPO_OPTION, github_session
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.repo.cli.app import app


@app.command("adopt-common", epilog=rules_epilog(rules.ADOPT_COMMON))
def adopt_common_cmd(
    ctx: typer.Context,
    version: Annotated[str | None, adoption_wiring.ADOPTED_VERSION_ARGUMENT] = None,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    no_merge: Annotated[bool, adoption_wiring.NO_MERGE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    skip_plugin: Annotated[bool, adoption_wiring.SKIP_PLUGIN_OPTION] = False,
    latest: Annotated[bool, adoption_wiring.LATEST_OPTION] = False,
    keep_worktree: Annotated[bool, adoption_wiring.KEEP_WORKTREE_OPTION] = False,
    skip_fast_forward: Annotated[
        bool,
        adoption_wiring.SKIP_FAST_FORWARD_OPTION,
    ] = False,
) -> None:
    """
    Move every pin on iglootools/common to a release, through a pull request.

    Moves the reusable workflows (to the release's commit), the iglootools command and
    the Renovate presets, makes the corrections lint-setup --fix makes, writes the
    workflows the release generates, regenerates the lock files, and runs the project's
    `iglootools repo gen` and `repo fmt`, in a temporary worktree started from GitHub's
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
    release = adoption_wiring.adopted_version_or_exit(github, version, latest=latest)
    try:
        sha = pins.tag_commit(github, release)
        if dry_run:
            found = planning.plan(root, release, sha)
            for line in adoption_output.format_adopt_preview(
                preview.preview(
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
            release,
            sha,
            merge_it=not no_merge,
            report=lambda event: say(adoption_output.format_adopt_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
            run_command=tool_runner(),
            workplace=workplace,
        )
    except (
        GitHubError,
        GitStepError,
        plugin.PluginError,
        adoption_outcome.KeptWorktreeError,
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
    if not skip_plugin and not adoption_wiring.update_plugins(on_release, release):
        raise typer.Exit(1)
