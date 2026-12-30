"""The `iglootools workspace sync` command, and printing what a sync did."""

import os
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from iglootools import parallel, process, rules
from iglootools.adoption import cli as adoption_cli, fromrelease
from iglootools.checkout import clone, output as checkout_output, sync
from iglootools.claude import output as claude_output, plugins
from iglootools.claude.plugin import PluginError
from iglootools.cliwiring import (
    Mark,
    ensure,
    marked,
    progress,
    rules_epilog,
    say,
    spinning,
    tally,
    warn,
)
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
)
from iglootools.preflight import requirements
from iglootools.workspace import output, toolchain
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.clone_cmd import clone_all
from iglootools.workspace.cli.options import (
    ADOPT_COMMON_OPTION,
    CACHE_TTL_OPTION,
    DRY_RUN_OPTION,
    FORCE_OPTION,
    REFRESH_OPTION,
    SKIP_INSTALL_OPTION,
    SKIP_PLUGINS_OPTION,
    VERBOSE_OPTION,
)
from iglootools.workspace.cli.session import start_session
from iglootools.workspace.cli.setup import print_setup, set_up_workspace
from iglootools.workspace.location import SENTINEL

WORKSPACE_PROJECT = "(workspace)"
"""
The workspace's name among the projects whose plugins sync installs: no repository
can have it, since GitHub allows no parenthesis in a name.
"""


@app.command(
    "sync",
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS, rules.THE_WORKSPACE),
)
def sync_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    skip_plugins: Annotated[bool, SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, FORCE_OPTION] = False,
    adopt_common: Annotated[bool, ADOPT_COMMON_OPTION] = False,
    verbose: Annotated[bool, VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Bring every checkout in line with GitHub, and report what needs a person.

    Clones and fetches as `clone` does. Then, in each checkout: switches to the default
    branch from any branch, warning when the branch it leaves has not merged, which is
    kept; leaves one with uncommitted changes where it is, unless --force, which stashes
    them first and says how to get them back; fast-forwards it where safe and checks
    it matches origin's, and deletes every branch whose latest pull request merged, on
    GitHub and locally, as `repo prune-branches` does; a local branch with commits
    the default branch lacks is kept; and runs mise install and mise deps install, so
    its tools and dependencies match what it now pins (--skip-install leaves them);
    and warns when its pins on common are behind the newest release, or wrong, which
    it leaves unless --adopt-common, which adopts that release once every checkout is
    fetched, with the release's own iglootools. Then installs or updates, at project
    scope, every Claude Code plugin each project and the workspace itself enable. Marks
    each repository, with its warnings and problems; with --verbose, also what was done,
    the branches kept and the other worktrees. Fails if there was any problem.
    """
    ensure(ctx, requirements.COMMON if adopt_common else requirements.WORKSPACE_MISE)
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    if not (session.workspace / SENTINEL).is_dir():
        warn(
            f"{session.workspace} is not set up as a workspace: run `iglootools "
            "workspace init` there first.",
        )
        raise typer.Exit(2)
    setup = set_up_workspace(
        session.workspace,
        session.github,
        version=None,
        dry_run=dry_run,
    )
    cloned = clone_all(
        session.workspace,
        session.repositories,
        fetch=True,
        dry_run=dry_run,
    )
    adopted = (
        not adopt_common
        or setup.release is None
        or adoption_cli.adopt_from_release(
            fromrelease.Scope.WORKSPACE,
            session.workspace,
            setup.release,
            dry_run=dry_run,
        )
    )
    present = [
        repository
        for repository, result in zip(session.repositories, cloned, strict=True)
        if result.action != clone.CloneAction.FAILED
        and clone.is_checkout(clone.checkout_path(session.workspace, repository))
    ]
    with progress("Syncing", [r.name for r in present]) as done:
        synced = parallel.each(
            present,
            lambda repository: sync.sync_one(
                clone.checkout_path(session.workspace, repository),
                repository,
                session.github,
                force=force,
                dry_run=dry_run,
                install=not skip_install,
                newest_common=setup.release,
                tools=process.captured(process.child_environment(os.environ)),
            ),
            on_done=lambda repository, _: done(repository.name),
        )
    plugin_sync = (
        plugins.PluginSync([], [])
        if skip_plugins
        else bring_plugins_up_to_date(
            [
                (WORKSPACE_PROJECT, session.workspace),
                *((r.name, clone.checkout_path(session.workspace, r)) for r in present),
            ],
            session.workspace,
            dry_run=dry_run,
        )
    )
    ok = print_sync(
        setup,
        cloned,
        synced,
        plugin_sync,
        verbose=verbose,
        dry_run=dry_run,
    )
    if not ok or not adopted:
        raise typer.Exit(1)


def bring_plugins_up_to_date(
    projects: Sequence[tuple[str, Path]],
    directory: Path,
    *,
    dry_run: bool,
) -> plugins.PluginSync:
    """
    Install or update the plugins each of *projects* enables, as sync does.

    *projects* are (name, checkout) pairs; the commands that concern no single project
    run in *directory*. Without `claude`, or when it cannot list what is installed,
    the step is a problem rather than an error.
    """
    if shutil.which("claude") is None:
        return plugins.PluginSync(
            [],
            [plugins.PluginSyncProblem(plugins.PluginSyncProblemKind.NO_CLAUDE)],
        )
    try:
        with spinning("Installing and updating the Claude Code plugins"):
            return plugins.sync_plugins(projects, directory, dry_run=dry_run)
    except PluginError as error:
        return plugins.PluginSync([], [error])


def print_sync(
    setup: toolchain.SetupResult,
    cloned: Sequence[clone.CloneResult],
    synced: Sequence[sync.SyncResult],
    plugin_sync: plugins.PluginSync,
    *,
    verbose: bool,
    dry_run: bool,
    did: str = "synced",
) -> bool:
    """
    Print each repository's block, then a summary; tell whether nothing failed.

    Each repository gets its marked header, with its warnings and problems. What was
    done, cloned or added, the branches kept and the worktrees are printed only when
    *verbose*; otherwise the summary says that --verbose lists them.
    """
    label = "[dry-run] " if dry_run else ""
    print_setup(setup, dry_run=dry_run, verbose=verbose)
    clone_problems = [
        f"{r.name}: {checkout_output.format_clone_failure(r.failure)}"
        for r in cloned
        if r.failure
    ]
    plugin_problems = [
        *(
            claude_output.format_plugin_sync_problem(problem)
            for problem in plugin_sync.problems
        ),
        *(
            f"workspace: {step.plugin}: "
            f"{claude_output.format_plugin_step_problem(step, step.problem)}"
            for step in _workspace_steps(plugin_sync)
            if step.problem is not None
        ),
    ]
    plugin_warnings = [
        claude_output.format_user_scoped(p) for p in plugin_sync.user_scoped
    ]
    done = _workspace_done(cloned, plugin_sync, dry_run=dry_run)
    for line in done if verbose else []:
        say(Text.assemble(label, marked(Mark.OK, line)))
    steps_by_project = {
        name: [step for step in plugin_sync.steps if step.project == name]
        for name in (result.name for result in synced)
    }
    blocks = [
        _sync_block(
            result,
            steps_by_project[result.name],
            verbose=verbose,
            dry_run=dry_run,
        )
        for result in synced
    ]
    for (header, lines, problems), result in zip(blocks, synced, strict=True):
        say(Text.assemble(label, header))
        for line in lines if verbose else []:
            say(f"  {line}")
        for warning in result.warnings:
            warn(
                marked(
                    Mark.WARNING,
                    checkout_output.format_sync_warning(warning, dry_run=dry_run),
                    indent=1,
                ),
            )
        for problem in problems:
            warn(marked(Mark.FAILED, problem, indent=1))
    everything = [
        *map(output.format_setup_problem, setup.problems),
        *clone_problems,
        *plugin_problems,
        *(problem for _, _, problems in blocks for problem in problems),
    ]
    for problem in [*clone_problems, *plugin_problems]:
        warn(marked(Mark.FAILED, problem))
    for warning in plugin_warnings:
        warn(marked(Mark.WARNING, warning))
    kept = sum(1 for result in synced if result.kept)
    warnings = sum(len(result.warnings) for result in synced) + len(plugin_warnings)
    summary = tally(
        [
            (len(synced), did, Mark.OK),
            (kept, "with branches kept", Mark.WARNING),
            (warnings, "warning(s)", Mark.WARNING),
            (len(everything), "problem(s)", Mark.FAILED),
        ],
    )
    hidden = not verbose and bool(
        setup.done or done or any(lines for _, lines, _ in blocks),
    )
    more = " Pass --verbose to list what was done." if hidden else ""
    say(Text.assemble(label, summary, ".", more))
    return not everything


def _workspace_done(
    cloned: Sequence[clone.CloneResult],
    plugin_sync: plugins.PluginSync,
    *,
    dry_run: bool,
) -> list[str]:
    """
    Return what sync did outside any one repository.

    The clones, the marketplaces added, and the workspace's own plugins.
    """
    cloned_it = "Would clone" if dry_run else "Cloned"
    added = "Would add" if dry_run else "Added"
    return [
        *(
            f"{cloned_it} {result.name}"
            for result in cloned
            if result.action == clone.CloneAction.CLONED
        ),
        *(f"{added} the marketplace {name}" for name in plugin_sync.added),
        *(
            f"workspace: {claude_output.format_plugin_step(step, dry_run=dry_run)}"
            for step in _workspace_steps(plugin_sync)
            if step.problem is None
        ),
    ]


def _workspace_steps(plugin_sync: plugins.PluginSync) -> list[plugins.PluginStep]:
    return [step for step in plugin_sync.steps if step.project == WORKSPACE_PROJECT]


def _sync_block(
    result: sync.SyncResult,
    steps: Sequence[plugins.PluginStep],
    *,
    verbose: bool,
    dry_run: bool,
) -> tuple[Text, list[str], list[str]]:
    """
    Return a repository's header, its lines, and its problems, ready to print.

    The header's mark is the worst the repository had: a problem, then a warning.
    Unless *verbose*, the header is the name alone, with a colon when warnings or
    problems follow it.
    """
    done = checkout_output.format_sync_done(result, dry_run=dry_run)
    lines = [
        *done,
        *(checkout_output.format_kept_branch(decision) for decision in result.kept),
        *(checkout_output.format_other_worktree(found) for found in result.worktrees),
        *(
            claude_output.format_plugin_step(step, dry_run=dry_run)
            for step in steps
            if step.problem is None
        ),
    ]
    problems = [
        *checkout_output.format_sync_problems(result),
        *(
            f"{step.plugin}: "
            f"{claude_output.format_plugin_step_problem(step, step.problem)}"
            for step in steps
            if step.problem is not None
        ),
    ]
    mark = Mark.FAILED if problems else Mark.WARNING if result.warnings else Mark.OK
    return (
        marked(mark, _sync_header(result, done, problems, verbose=verbose)),
        lines,
        problems,
    )


def _sync_header(
    result: sync.SyncResult,
    done: Sequence[str],
    problems: Sequence[str],
    *,
    verbose: bool,
) -> str:
    """Return a repository's header, saying it is up to date when nothing follows."""
    followed = bool(problems or result.warnings) or (
        verbose and bool(done or result.kept)
    )
    match (followed, verbose):
        case (True, _):
            return f"{result.name}:"
        case (False, True):
            return f"{result.name}: up to date"
        case (False, False):
            return result.name
