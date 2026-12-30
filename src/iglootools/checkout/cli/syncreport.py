"""Print what syncing or pruning checkouts did, their plugins included."""

import shutil
from collections.abc import Sequence
from pathlib import Path

from rich.text import Text

from iglootools.checkout import clone, output as checkout_output, sync
from iglootools.claude import output as claude_output, plugins
from iglootools.claude.plugin import PluginError
from iglootools.cliwiring import (
    Mark,
    marked,
    say,
    spinning,
    tally,
    warn,
)

WORKSPACE_PROJECT = "(workspace)"
"""
The workspace's name among the projects whose plugins sync installs: no repository
can have it, since GitHub allows no parenthesis in a name.
"""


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
    cloned: Sequence[clone.CloneResult],
    synced: Sequence[sync.SyncResult],
    plugin_sync: plugins.PluginSync,
    *,
    verbose: bool,
    dry_run: bool,
    did: str = "synced",
    setup_problems: int = 0,
    setup_done: bool = False,
) -> bool:
    """
    Print each repository's block, then a summary; tell whether nothing failed.

    Each repository gets its marked header, with its warnings and problems. What was
    done, cloned or added, the branches kept and the worktrees are printed only when
    *verbose*; otherwise the summary says that --verbose lists them. The summary
    also counts *setup_problems*, and hints at --verbose when *setup_done*: what the
    caller printed first, of setting the workspace up.
    """
    label = "[dry-run] " if dry_run else ""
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
        *clone_problems,
        *plugin_problems,
        *(problem for _, _, problems in blocks for problem in problems),
    ]
    for problem in [*clone_problems, *plugin_problems]:
        warn(marked(Mark.FAILED, problem))
    for warning in plugin_warnings:
        warn(marked(Mark.WARNING, warning))
    problem_count = setup_problems + len(everything)
    kept = sum(1 for result in synced if result.kept)
    warnings = sum(len(result.warnings) for result in synced) + len(plugin_warnings)
    summary = tally(
        [
            (len(synced), did, Mark.OK),
            (kept, "with branches kept", Mark.WARNING),
            (warnings, "warning(s)", Mark.WARNING),
            (problem_count, "problem(s)", Mark.FAILED),
        ],
    )
    hidden = not verbose and bool(
        setup_done or done or any(lines for _, lines, _ in blocks),
    )
    more = " Pass --verbose to list what was done." if hidden else ""
    say(Text.assemble(label, summary, ".", more))
    return not problem_count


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
