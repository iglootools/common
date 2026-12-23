"""The `iglootools workspace` commands: work on every project of the organization."""

import dataclasses
import json
import os
import shlex
import shutil
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.live import Live
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from iglootools import parallel, pins
from iglootools.adoption import (
    adopt as adoption,
    adopt_all as everywhere,
    cli as adoption_cli,
    output as adoption_output,
)
from iglootools.build import cli as build_cli, tasks
from iglootools.checks import cli as checks_cli, registry
from iglootools.checks.coverage import Coverage, ToolConfigError
from iglootools.checks.output import coverage_json, format_coverage
from iglootools.claude import output as claude_output, plugin, plugins
from iglootools.claude.plugin import PluginError
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    Mark,
    OutputFormat,
    emit,
    ensure,
    github_client,
    invocation,
    marked,
    progress,
    resolve_workspace_or_exit,
    say,
    spinning,
    styled,
    tally,
    warn,
)
from iglootools.dependencies import output as dependencies_output, renovate
from iglootools.github import (
    cli as github_cli,
    events,
    merge,
    output as github_output,
    settings,
)
from iglootools.github.client import GitHub, GitHubError
from iglootools.github.repositories import (
    DEFAULT_MAX_AGE,
    ORGANIZATION,
    ListingCacheError,
    OrganizationRepository,
    listing,
    parse_max_age,
)
from iglootools.preflight import requirements
from iglootools.project import ProjectError, load_settings
from iglootools.projectsetup import cli as setup_cli
from iglootools.workspace import clone, output, run, status, sync, toolchain
from iglootools.workspace.location import SENTINEL, cache_dir

app = typer.Typer(
    help="Work on every repository of the organization, checked out in the workspace.",
    no_args_is_help=True,
)

WORKSPACE_PROJECT = "(workspace)"
"""
The workspace's name among the projects whose plugins sync installs: no repository
can have it, since GitHub allows no parenthesis in a name.
"""
DRY_RUN_OPTION = typer.Option(
    "--dry-run",
    "-n",
    help="Say what would be done, change nothing.",
)


SKIP_PLUGINS_OPTION = typer.Option(
    "--skip-plugins",
    help="Leave the Claude Code plugins the projects enable as they are.",
)
SKIP_INSTALL_OPTION = typer.Option(
    "--skip-install",
    help="Do not run mise install and mise deps install in each checkout.",
)
FORCE_OPTION = typer.Option(
    "--force",
    help="Stash a checkout's uncommitted changes, so it switches to the default branch "
    "too.",
)
VERBOSE_OPTION = typer.Option(
    "--verbose",
    "-v",
    help="Also list what was done: what was cloned, switched, fast-forwarded, pruned "
    "and installed, the branches kept and the other worktrees.",
)
FETCH_OPTION = typer.Option(
    "--fetch/--no-fetch",
    help="Fetch each checkout first, so it is compared with origin as it is.",
)
MERGE_OPTION = typer.Option(
    "--merge",
    help="Merge each one once its checks pass, as merge-when-green does.",
)


CACHE_TTL_OPTION = typer.Option(
    "--cache-ttl",
    help="Reuse the cached repository listing while younger than this: 7d, 12h, "
    "30m; 0 lists the repositories again.",
)
REFRESH_OPTION = typer.Option(
    "--refresh",
    help="List the organization's repositories again, ignoring the cache.",
)


@dataclass(frozen=True)
class _Session:
    """The workspace, a GitHub client, and the repositories to work on."""

    workspace: Path
    github: GitHub
    repositories: list[OrganizationRepository]


def _session(
    ctx: typer.Context,
    *,
    cache_ttl: str,
    refresh: bool,
    announce: Callable[[str], None] = say,
) -> _Session:
    """
    Find the workspace and list the organization's repositories, or exit.

    The listing comes from the workspace's cache while younger than *cache_ttl*, unless
    *refresh*, and is kept there whenever the workspace's marker directory exists.
    Archived repositories are left out, and said so: they take no change.
    *announce* prints that, the workspace found and the listing's age; a command
    printing JSON sends them to stderr, keeping stdout to the JSON.
    """
    ensure(ctx, requirements.GITHUB)
    try:
        max_age = parse_max_age(cache_ttl)
    except ValueError:
        warn(f"--cache-ttl takes 7d, 12h, 30m or 0, not {cache_ttl!r}.")
        raise typer.Exit(2) from None
    workspace = resolve_workspace_or_exit(invocation(ctx).root, announce=announce)
    cache = cache_dir(workspace)
    github = github_client(ctx)
    now = datetime.now(UTC)
    try:
        with spinning("Listing the organization's repositories"):
            listed = listing(github, cache, max_age=max_age, refresh=refresh, now=now)
    except GitHubError as error:
        warn(error.detail)
        raise typer.Exit(1) from None
    except ListingCacheError as error:
        warn(
            f"{error.path} cannot be read ({error.detail}); --refresh lists the "
            "repositories again and rewrites it.",
        )
        raise typer.Exit(1) from None
    if listed.cached:
        announce(
            f"Repositories as listed {_ago(now - listed.listed_at)} ago "
            "(--refresh lists them again).",
        )
    found = listed.repositories
    archived = [repository.name for repository in found if repository.archived]
    if archived:
        announce(f"Skipping archived: {', '.join(archived)}.")
    return _Session(
        workspace,
        github,
        [repository for repository in found if not repository.archived],
    )


def _ago(age: timedelta) -> str:
    """Say how long ago, to the largest whole unit: 3 days, 5 hours, 12 minutes."""
    days, hours, minutes = age.days, age.seconds // 3600, age.seconds // 60 % 60
    found = next(
        (
            (value, name)
            for value, name in ((days, "day"), (hours, "hour"), (minutes, "minute"))
            if value
        ),
        None,
    )
    if found is None:
        return "less than a minute"
    amount, unit = found
    return f"{amount} {unit}{'' if amount == 1 else 's'}"


@app.command("init")
def init_cmd(
    ctx: typer.Context,
    *,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Set the current directory, or --root, up as the iglootools workspace.

    Creates .iglootools-workspace/, which marks the workspace and holds what the
    commands reuse, and sets the workspace up as a project without Python of
    its own: a pyproject.toml pinning iglootools to common's newest release and a
    mise.toml from common's, installed with uv, so `iglootools` works there bare;
    and a .claude/settings.json enabling the iglootools plugin, which sync installs.
    Safe to run again; workspace sync keeps the files on the newest release. Refuses
    inside a git checkout, which is a project, not the directory that holds them.
    Clones nothing: `iglootools workspace sync` does, next.
    """
    root = invocation(ctx).root
    if (root / ".git").exists():
        warn(
            f"{root} is a git checkout. Run `iglootools workspace init` in the "
            "directory that holds the checkouts, or pass --root.",
        )
        raise typer.Exit(2)
    ensure(ctx, requirements.GITHUB)
    marker = (
        []
        if (root / SENTINEL).is_dir()
        else [toolchain.SetupStep(toolchain.SetupStepKind.CREATE, name=SENTINEL)]
    )
    created = (
        marker
        if dry_run
        else toolchain.set_up(
            root,
            marker,
            run=run.captured(run.child_environment(os.environ)),
        ).done
    )
    setup = _set_up_workspace(root, github_client(ctx), version=None, dry_run=dry_run)
    _print_setup(
        toolchain.SetupResult([*created, *setup.done], setup.problems),
        dry_run=dry_run,
    )
    if setup.problems:
        raise typer.Exit(1)
    say("Next: `iglootools workspace sync`, to clone the organization's repositories.")


@app.command("clone")
def clone_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    fetch: Annotated[
        bool,
        typer.Option(
            "--fetch/--no-fetch",
            help="Fetch the repositories already cloned, pruning stale remote refs.",
        ),
    ] = True,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Clone every repository of the organization the workspace lacks, and fetch the rest.

    Clones over SSH, or over HTTPS when every checkout already there uses it, into
    <workspace>/<repository>. Reports a directory there that is not a checkout, or
    whose origin is another repository, and leaves it alone. Archived repositories are
    skipped.
    """
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    results = clone_all(
        session.workspace,
        session.repositories,
        fetch=fetch,
        dry_run=dry_run,
    )
    if not _print_clone(results, dry_run=dry_run):
        raise typer.Exit(1)


@app.command("sync")
def sync_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    skip_plugins: Annotated[bool, SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, FORCE_OPTION] = False,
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
    its tools and dependencies match what it now pins (--skip-install leaves them).
    Then installs or updates, at project scope, every Claude Code plugin each project
    and the workspace itself enable. Marks each repository, with its warnings and
    problems; with --verbose, also what was done, the branches kept and the other
    worktrees. Fails if there was any problem.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    if not (session.workspace / SENTINEL).is_dir():
        warn(
            f"{session.workspace} is not set up as a workspace: run `iglootools "
            "workspace init` there first.",
        )
        raise typer.Exit(2)
    setup = _set_up_workspace(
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
                tools=run.captured(run.child_environment(os.environ)),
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
    if not ok:
        raise typer.Exit(1)


@app.command("prune-branches")
def prune_branches_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    verbose: Annotated[bool, VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Delete every merged branch of every checkout, on GitHub and locally.

    What sync does to branches, without cloning, moving the default branch or updating
    plugins. In each checkout the workspace has: fetches, leaves a clean checkout on a
    merged branch for the default branch, removes the worktrees Claude Code's agents
    left with nothing unmerged, and deletes every branch whose latest pull request
    merged; a local branch with commits the default branch lacks is kept. Marks each
    repository, with its warnings and problems; with --verbose, also what was deleted
    and the branches kept. Fails if there was any problem.
    """
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    present = [
        repository
        for repository in session.repositories
        if clone.is_checkout(clone.checkout_path(session.workspace, repository))
    ]
    with progress("Pruning", [r.name for r in present]) as done:
        pruned = parallel.each(
            present,
            lambda repository: prune_checkout(
                clone.checkout_path(session.workspace, repository),
                repository,
                session.github,
                dry_run=dry_run,
            ),
            on_done=lambda repository, _: done(repository.name),
        )
    if not print_sync(
        toolchain.SetupResult(),
        [],
        pruned,
        plugins.PluginSync([], []),
        verbose=verbose,
        dry_run=dry_run,
        did="pruned",
    ):
        raise typer.Exit(1)


def prune_checkout(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    dry_run: bool,
) -> sync.SyncResult:
    """Fetch the checkout at *path*, unless *dry_run*, then prune its merged ones."""
    fetched = None if dry_run else clone.fetch_origin(path)
    if fetched:
        return sync.SyncResult(repository.name, problems=[fetched])
    return sync.prune_one(path, repository, github, dry_run=dry_run)


def _set_up_workspace(
    workspace: Path,
    github: GitHub,
    *,
    version: str | None,
    dry_run: bool,
) -> toolchain.SetupResult:
    """Put the workspace's iglootools on release *version*; the newest if None."""
    with spinning("Setting up the workspace's own iglootools"):
        try:
            found = (
                toolchain.recommended(github)
                if version is None
                else toolchain.at_release(github, version)
            )
        except (GitHubError, toolchain.ToolchainError) as error:
            return toolchain.SetupResult(problems=[error])
        steps = toolchain.plan_set_up(toolchain.read_setup_state(workspace), found)
        if dry_run:
            return toolchain.SetupResult(steps)
        return toolchain.set_up(
            workspace,
            steps,
            run=run.captured(run.child_environment(os.environ)),
        )


def _print_setup(
    setup: toolchain.SetupResult,
    *,
    dry_run: bool,
    verbose: bool = True,
) -> None:
    """
    Print what setting the workspace up did, under a `workspace:` header.

    Unless *verbose*, only its problems: what went well is left out.
    """
    done = setup.done if verbose else []
    if done or setup.problems:
        say(f"{'[dry-run] ' if dry_run else ''}workspace:")
        for step in done:
            say(
                marked(
                    Mark.OK,
                    output.format_setup_step(step, dry_run=dry_run),
                    indent=1,
                ),
            )
        for problem in setup.problems:
            warn(marked(Mark.FAILED, output.format_setup_problem(problem), indent=1))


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
    _print_setup(setup, dry_run=dry_run, verbose=verbose)
    clone_problems = [
        f"{r.name}: {output.format_clone_failure(r.failure)}"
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
                    output.format_sync_warning(warning, dry_run=dry_run),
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
    done = output.format_sync_done(result, dry_run=dry_run)
    lines = [
        *done,
        *(output.format_kept_branch(decision) for decision in result.kept),
        *(output.format_other_worktree(found) for found in result.worktrees),
        *(
            claude_output.format_plugin_step(step, dry_run=dry_run)
            for step in steps
            if step.problem is None
        ),
    ]
    problems = [
        *output.format_sync_problems(result),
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


@app.command("status")
def status_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    fetch: Annotated[bool, FETCH_OPTION] = True,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Show where every repository stands, changing nothing but fetched refs.

    For each: the branch its checkout is on, its uncommitted changes, its default
    branch's commits ahead of and behind origin's, its other local branches and
    worktrees, and its open pull requests, Renovate's among them. Clones nothing: a
    repository the workspace lacks shows as not cloned. Fails if a status could not
    be read.
    """
    session = _session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Reading the status",
        [r.name for r in session.repositories],
    ) as done:
        found = parallel.each(
            session.repositories,
            lambda repository: status.read_status(
                clone.checkout_path(session.workspace, repository),
                repository,
                session.github,
                fetch=fetch,
            ),
            on_done=lambda repository, _: done(repository.name),
        )
    match output:
        case OutputFormat.JSON:
            emit(json.dumps([_status_json(row) for row in found], indent=2), file)
        case OutputFormat.HUMAN:
            print_status(found, file)
    if any(row.problem for row in found):
        raise typer.Exit(1)


def _status_json(row: status.RepositoryStatus) -> dict[str, object]:
    """Return a status row as JSON, its problem worded, or "" when there is none."""
    return {
        **{
            field.name: getattr(row, field.name)
            for field in dataclasses.fields(row)
            if field.name != "problem"
        },
        "problem": output.format_status_problem(row.problem) if row.problem else "",
    }


def print_status(found: Sequence[status.RepositoryStatus], file: Path | None) -> None:
    """Print a row per repository, to *file* or the terminal; warn of each problem."""
    table = Table()
    for header in ("repository", "branch"):
        table.add_column(header, no_wrap=True)
    for header in ("changes", "vs origin", "branches", "worktrees", "PRs"):
        table.add_column(header)
    for row in found:
        table.add_row(*_status_cells(row))
    if file is None:
        Console(highlight=False).print(table)
    else:
        with file.open("w", encoding="utf-8") as handle:
            Console(file=handle, highlight=False, width=200).print(table)
    for row in found:
        if row.problem:
            problem = output.format_status_problem(row.problem)
            warn(marked(Mark.FAILED, f"{row.name}: {problem}"))


def _status_mark(row: status.RepositoryStatus) -> Mark:
    """
    Return how a repository stands at a glance.

    Failed when its status could not be read, skipped when not cloned, a warning when
    its checkout differs from origin's default branch: changes, commits ahead or
    behind, or a detached HEAD.
    """
    match row:
        case status.RepositoryStatus(problem=problem) if problem:
            return Mark.FAILED
        case status.RepositoryStatus(cloned=False):
            return Mark.SKIPPED
        case _ if row.changes or row.ahead or row.behind or not row.branch:
            return Mark.WARNING
        case _:
            return Mark.OK


def _status_cells(row: status.RepositoryStatus) -> list[Text]:
    """Return a status row's cells, as Text: names are not markup."""
    pulls = Text(
        f"{row.open_pulls}"
        + (f" ({row.renovate_pulls} Renovate)" if row.renovate_pulls else ""),
    )
    name = marked(_status_mark(row), row.name)
    if not row.cloned:
        empty = [Text()] * 4
        return [name, styled("not cloned", Mark.SKIPPED), *empty, pulls]
    standing = (
        styled("up to date", Mark.OK)
        if not row.ahead and not row.behind
        else styled(
            ", ".join(
                [
                    *([f"{row.ahead} ahead"] if row.ahead else []),
                    *([f"{row.behind} behind"] if row.behind else []),
                ],
            ),
            Mark.WARNING,
        )
    )
    return [
        name,
        Text(row.branch) if row.branch else styled("detached", Mark.WARNING),
        styled(str(row.changes), Mark.WARNING) if row.changes else Text(),
        standing,
        Text(str(len(row.branches)) if row.branches else ""),
        Text(str(row.worktrees) if row.worktrees else ""),
        pulls,
    ]


JOBS_OPTION = typer.Option(
    "--jobs",
    "-j",
    min=0,
    help="How many projects run at once; 0, the default, runs them all.",
)


@app.command("run", context_settings=build_cli.EXTRA_ARGS)
def run_cmd(
    ctx: typer.Context,
    task: Annotated[str, typer.Argument(help="The mise task to run in each project.")],
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run one mise task in every project of the workspace, and say where it passed.

    Arguments after the task go to it, as `iglootools repo run` passes them. Each
    project's output goes to a log file, named at the end; a failure shows the end of
    its log. A repository that is not cloned, or has no such task, is skipped. The task
    runs in the project's own environment, not common's. Fails if it failed anywhere.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    if dry_run:
        _preview_run(session, task, ctx.args)
        return
    log_dir = Path(tempfile.mkdtemp(prefix="iglootools-run-"))
    runner = run.logged(run.child_environment(os.environ))
    command = shlex.join(tasks.mise_command(task, ctx.args))
    say(f"Running {command} in each project")
    with progress(
        f"Running {command}",
        [r.name for r in session.repositories],
    ) as done:

        def finished(repository: OrganizationRepository, result: run.TaskRun) -> None:
            _print_run(result)
            done(repository.name)

        results = parallel.each(
            session.repositories,
            lambda repository: run.run_in(
                session.workspace,
                repository,
                task,
                ctx.args,
                log_dir,
                run=runner,
            ),
            jobs=jobs or None,
            on_done=finished,
        )
    if not _print_run_summary(results, log_dir):
        raise typer.Exit(1)


@app.command("preflight", context_settings=build_cli.EXTRA_ARGS)
def preflight_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run every project's preflight task: every lint and test, what CI runs.

    `iglootools workspace run preflight`, with the same options; arguments after them
    go to the task. Run it before review of a change made in several projects at once.
    """
    run_cmd(
        ctx,
        "preflight",
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


@app.command("preflight-quick", context_settings=build_cli.EXTRA_ARGS)
def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run every project's preflight-quick task: every lint and the fast tests.

    `iglootools workspace run preflight-quick`, with the same options; arguments after
    them go to the task. Run it before each commit of a change made in several projects.
    """
    run_cmd(
        ctx,
        "preflight-quick",
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


CHECK_ARGUMENT = typer.Argument(
    help="One check or group of the family, run as its mise task (`lint types` runs"
    " lint-types); every one without.",
    show_default=False,
)


def _family_task(family: str, check: str | None) -> str:
    """Return the mise task running *check* of *family*: generators go unprefixed."""
    if check is None:
        return family
    return check if family == "gen" else f"{family}-{check}"


def _family_command(family: str, summary: str) -> None:
    def command(
        ctx: typer.Context,
        check: Annotated[str | None, CHECK_ARGUMENT] = None,
        *,
        cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
        refresh: Annotated[bool, REFRESH_OPTION] = False,
        jobs: Annotated[int, JOBS_OPTION] = 0,
        dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    ) -> None:
        run_cmd(
            ctx,
            _family_task(family, check),
            cache_ttl=cache_ttl,
            refresh=refresh,
            jobs=jobs,
            dry_run=dry_run,
        )

    app.command(
        family,
        context_settings=build_cli.EXTRA_ARGS,
        help=(
            f"{summary}\n\n`iglootools workspace run {family}`, or the task of the"
            " check named, in each project, through its own iglootools, so each"
            " project runs the checks of the release it pins. A project without the"
            " task is skipped."
        ),
    )(command)


_family_command("lint", "Run every project's lints, or one check or group of them.")
_family_command("fmt", "Format every project's files, or with one formatter.")
_family_command("gen", "Regenerate what every project generates, or one generator.")
_family_command("lock", "Regenerate every project's lock files, or one of them.")
_family_command("test", "Run every project's tests, or one suite.")


@app.command("lint-common-pins")
def lint_common_pins_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
) -> None:
    """
    Fail when any project's pins on iglootools/common disagree or adopt would miss one.

    `repo lint-common-pins` in every checkout the workspace has, which says the release
    each project pins, then whether they all pin the same one: `adopt-common` moves
    them to one. A repository that is not cloned is skipped, and so is common, which
    pins nothing of itself. Fails if any project's pins have a problem.
    """
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    releases: dict[str, list[str]] = {}
    failed = False
    for repository in session.repositories:
        path = clone.checkout_path(session.workspace, repository)
        if repository.repository == pins.COMMON:
            # Its pins are the examples its tests and docs give, not pins of its own.
            continue
        if not clone.is_checkout(path):
            say(marked(Mark.SKIPPED, f"{repository.name}: not cloned"))
            continue
        linted = pins.lint(path)
        if linted.issues:
            failed = True
            say(marked(Mark.FAILED, f"{repository.name}:"))
            for issue in linted.issues:
                warn(marked(Mark.FAILED, issue, indent=1))
        elif linted.count:
            releases.setdefault(linted.release, []).append(repository.name)
            say(marked(Mark.OK, f"{repository.name}: v{linted.release}"))
        else:
            say(
                marked(
                    Mark.SKIPPED,
                    f"{repository.name}: no pins on iglootools/common",
                ),
            )
    if len(releases) > 1:
        on = "; ".join(
            f"v{release}: {', '.join(names)}"
            for release, names in sorted(releases.items())
        )
        say(marked(Mark.WARNING, f"The projects pin different releases ({on})."))
    if failed:
        raise typer.Exit(1)


@app.command("lint-setup")
def lint_setup_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
) -> None:
    """
    Fail when any project's own files break a rule of the project-setup guidelines.

    `repo lint-setup` in every checkout the workspace has. A repository that is not
    cloned, or has no mise.toml, so is no project, is skipped. Fails if any project
    breaks a rule.
    """
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    failed = False
    for repository in session.repositories:
        path = clone.checkout_path(session.workspace, repository)
        if not clone.is_checkout(path) or not (path / "mise.toml").is_file():
            say(marked(Mark.SKIPPED, f"{repository.name}: no project here"))
            continue
        findings = setup_cli.lint_project(path)
        failed = failed or bool(findings)
        say(marked(Mark.FAILED if findings else Mark.OK, repository.name))
        for finding in findings:
            say(f"  {setup_cli.format_finding(finding)}")
    if failed:
        raise typer.Exit(1)


@app.command("checks")
def checks_cmd(
    ctx: typer.Context,
    *,
    files: Annotated[bool, checks_cli.FILES_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
) -> None:
    """
    List every project's checks, with the tracked files each one reads.

    `repo checks` in every checkout the workspace has, as this release of iglootools
    declares the checks. A repository that is not cloned, or has no mise.toml, so is no
    project, is skipped. Fails if a project's settings or tool configuration cannot be
    read.
    """
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh, announce=warn)
    found: dict[str, Coverage] = {}
    failed = False
    for repository in session.repositories:
        path = clone.checkout_path(session.workspace, repository)
        if not clone.is_checkout(path) or not (path / "mise.toml").is_file():
            warn(marked(Mark.SKIPPED, f"{repository.name}: no project here"))
            continue
        try:
            found[repository.name] = checks_cli.coverage_of(path, load_settings(path))
        except ProjectError:
            failed = True
            warn(
                marked(
                    Mark.FAILED,
                    f"{repository.name}: [tool.iglootools] cannot be read; run"
                    f" 'iglootools --root {path} repo checks' for why",
                ),
            )
        except (registry.UnknownNeedError, ToolConfigError) as error:
            failed = True
            warn(
                marked(
                    Mark.FAILED,
                    f"{repository.name}: {checks_cli.format_coverage_error(error)}",
                ),
            )
    match output:
        case OutputFormat.JSON:
            data = {name: coverage_json(coverage) for name, coverage in found.items()}
            emit(json.dumps({"projects": data}, indent=2), file)
        case OutputFormat.HUMAN:
            emit(
                "\n".join(
                    line
                    for name, coverage in found.items()
                    for line in [
                        name,
                        *(
                            f"  {line}"
                            for line in format_coverage(coverage, files=files)
                        ),
                    ]
                ),
                file,
            )
    if failed:
        raise typer.Exit(1)


def _preview_run(session: _Session, task: str, args: Sequence[str]) -> None:
    command = shlex.join(tasks.mise_command(task, args))
    for repository in session.repositories:
        path = clone.checkout_path(session.workspace, repository)
        if not clone.is_checkout(path):
            say(f"[dry-run] {repository.name}: not cloned, skipped")
            continue
        try:
            has_task = task in {found.name for found in tasks.list_tasks(path)}
        except tasks.TaskListError as error:
            warn(f"[dry-run] {repository.name}: mise: {error}")
            continue
        say(
            f"[dry-run] {repository.name}: would run {command}"
            if has_task
            else f"[dry-run] {repository.name}: has no task {task!r}, skipped",
        )


def _print_run(result: run.TaskRun) -> None:
    """Print how the task ended in one project, with the end of its log if it failed."""
    match result.outcome:
        case run.RunOutcome.PASSED:
            say(marked(Mark.OK, f"{result.name}: passed in {result.seconds:.0f}s"))
        case run.RunOutcome.SKIPPED:
            say(marked(Mark.SKIPPED, f"{result.name}: skipped, {_reason(result)}"))
        case run.RunOutcome.FAILED:
            warn(marked(Mark.FAILED, f"{result.name}: failed, {_reason(result)}"))
            for line in result.tail:
                warn(f"  | {line}")


def _reason(result: run.TaskRun) -> str:
    return output.format_run_reason(result.reason) if result.reason else ""


def _print_run_summary(results: Sequence[run.TaskRun], log_dir: Path) -> bool:
    """Print the count of each outcome and the logs' directory; tell if none failed."""
    counts = Counter(result.outcome for result in results)
    summary = tally(
        [
            (counts[run.RunOutcome.PASSED], "passed", Mark.OK),
            (counts[run.RunOutcome.FAILED], "failed", Mark.FAILED),
            (counts[run.RunOutcome.SKIPPED], "skipped", Mark.SKIPPED),
        ],
    )
    say(Text.assemble(summary, f". Logs: {log_dir}"))
    return not counts[run.RunOutcome.FAILED]


@app.command("renovate")
def renovate_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    merge_them: Annotated[bool, MERGE_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List the open Renovate and Dependabot pull requests, and merge them.

    Across the organization: Renovate's routine updates and Dependabot's security
    updates. Each comes with the dependencies it updates, as its description lists
    them (the first few; JSON gives them all), and what merge-when-green would do
    next: merge, wait for its checks, or refuse, and why. With --merge, merges every
    one it would not refuse, once its checks pass, deleting its branch: the
    repositories at once, the pull requests of one repository one after the other.
    Fails if one could not be read, or was not merged.
    """
    session = _session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Reading the Renovate and Dependabot pull requests",
        [r.name for r in session.repositories],
    ) as done:
        found = parallel.each(
            session.repositories,
            lambda repository: renovate_pulls(session.github, repository),
            on_done=lambda repository, _: done(repository.name),
        )
    pulls = [pull for pulls, _ in found for pull in pulls]
    problems = [problem for _, problem in found if problem]
    match output:
        case OutputFormat.JSON:
            emit(json.dumps([pull_json(pull) for pull in pulls], indent=2), file)
        case OutputFormat.HUMAN:
            print_pulls(pulls, file)
    for problem in [
        *problems,
        *(f"{pull_name(p)}: {p.error.detail}" for p in pulls if p.error),
    ]:
        warn(marked(Mark.FAILED, problem))
    merged_ok = (
        merge_pulls(session.github, pulls, dry_run=dry_run) if merge_them else True
    )
    if problems or any(pull.error for pull in pulls) or not merged_ok:
        raise typer.Exit(1)


def renovate_pulls(
    github: GitHub,
    repository: OrganizationRepository,
) -> tuple[list[renovate.RenovatePull], str]:
    """
    Return *repository*'s open Renovate and Dependabot pull requests.

    Or why they are unreadable, in place of them.
    """
    try:
        return renovate.find_pulls(github, repository), ""
    except GitHubError as error:
        return [], f"{repository.name}: {error.detail}"


def pull_name(pull: renovate.RenovatePull) -> str:
    """Name a pull request as `<repository>#<number>`."""
    return f"{pull.repository.name}#{pull.number}"


def _verdict_text(pull: renovate.RenovatePull) -> Text:
    """Return what merge-when-green would do next, coloured by how well it goes."""
    if pull.verdict is None:
        return styled("not assessed", Mark.FAILED)
    mark = {
        merge.Action.MERGE: Mark.OK,
        merge.Action.WAIT: Mark.WARNING,
        merge.Action.REFUSE: Mark.FAILED,
        merge.Action.DONE: Mark.SKIPPED,
    }[pull.verdict.action]
    reason = github_output.format_verdict(pull.verdict)
    return styled(f"{pull.verdict.action}: {reason}", mark)


def pull_json(pull: renovate.RenovatePull) -> dict[str, object]:
    """Return a dependency update pull request as the JSON output names its fields."""
    return {
        "repository": pull.repository.name,
        "number": pull.number,
        "title": pull.title,
        "updates": [dataclasses.asdict(update) for update in pull.updates],
        "action": str(pull.verdict.action) if pull.verdict else None,
        "reason": github_output.format_verdict(pull.verdict) if pull.verdict else None,
        "problem": pull.error.detail if pull.error else "",
    }


UPDATES_SHOWN = 5
"""The most lines of updates a pull request takes in the table; JSON lists them all."""


def _pull_text(pull: renovate.RenovatePull) -> Text:
    """Return a pull request's title, with what it updates on the lines under it."""
    return Text("\n").join(
        [
            Text(pull.title),
            *(
                Text(line, style="dim")
                for line in dependencies_output.format_updates(
                    pull.updates,
                    limit=UPDATES_SHOWN,
                )
            ),
        ],
    )


def print_pulls(pulls: Sequence[renovate.RenovatePull], file: Path | None) -> None:
    """Print the pull requests, what they update and their verdicts."""
    if not pulls:
        emit("No open Renovate or Dependabot pull request.", file)
        return
    table = Table()
    table.add_column("pull request", no_wrap=True)
    table.add_column("title")
    table.add_column("next")
    for pull in pulls:
        table.add_row(Text(pull_name(pull)), _pull_text(pull), _verdict_text(pull))
    if file is None:
        Console(highlight=False).print(table)
    else:
        with file.open("w", encoding="utf-8") as handle:
            Console(file=handle, highlight=False, width=200).print(table)


def merge_pulls(
    github: GitHub,
    pulls: Sequence[renovate.RenovatePull],
    *,
    dry_run: bool,
) -> bool:
    """Merge each pull request not refused, by repository; tell whether all merged."""
    chosen = [pull for pull in pulls if pull.mergeable]
    for pull in pulls:
        if not pull.mergeable and pull.verdict is not None:
            say(
                marked(
                    Mark.SKIPPED,
                    f"Leaving {pull_name(pull)}: "
                    f"{github_output.format_verdict(pull.verdict)}.",
                ),
            )
    if dry_run:
        for pull in chosen:
            say(f"[dry-run] Would merge {pull_name(pull)} once its checks pass.")
        return True
    groups = [
        [pull for pull in chosen if pull.repository.name == name]
        for name in dict.fromkeys(pull.repository.name for pull in chosen)
    ]

    def merge_group(
        group: list[renovate.RenovatePull],
        sleep: parallel.Sleep,
    ) -> Sequence[
        tuple[
            renovate.RenovatePull,
            merge.Outcome | GitHubError | parallel.CancelledError,
        ]
    ]:
        try:
            return renovate.merge_all(
                github,
                group,
                sleep=sleep,
                now=time.monotonic,
                report=lambda pull: (
                    lambda event: say(
                        f"[{pull_name(pull)}] {github_output.format_event(event)}",
                    )
                ),
            )
        except parallel.CancelledError as error:
            return [(pull, error) for pull in group]

    results = [
        result
        for group in parallel.each_interruptible(
            groups,
            merge_group,
            stop=threading.Event(),
        )
        for result in group
    ]
    for pull, outcome in results:
        match outcome:
            case merge.Outcome(merged=True):
                say(marked(Mark.OK, f"{pull_name(pull)}: merged."))
            case merge.Outcome():
                reason = github_output.format_merge_outcome(outcome)
                warn(marked(Mark.FAILED, f"{pull_name(pull)}: not merged, {reason}."))
            case GitHubError():
                warn(
                    marked(
                        Mark.FAILED,
                        f"{pull_name(pull)}: not merged, {outcome.detail}.",
                    ),
                )
            case parallel.CancelledError():
                warn(
                    marked(
                        Mark.FAILED,
                        f"{pull_name(pull)}: not merged, "
                        "interrupted; run again to resume.",
                    ),
                )
    return all(
        isinstance(outcome, merge.Outcome) and outcome.merged for _, outcome in results
    )


def clone_all(
    workspace: Path,
    repositories: Sequence[OrganizationRepository],
    *,
    fetch: bool,
    dry_run: bool,
) -> list[clone.CloneResult]:
    """Clone or fetch each of *repositories* at once, as the clone command does."""
    protocol = clone.infer_protocol(clone.existing_origins(workspace, repositories))
    with progress(
        "Cloning and fetching" if fetch else "Cloning",
        [r.name for r in repositories],
    ) as done:
        return parallel.each(
            repositories,
            lambda repository: clone.clone_one(
                workspace,
                repository,
                protocol,
                fetch=fetch,
                dry_run=dry_run,
            ),
            on_done=lambda repository, _: done(repository.name),
        )


def _print_clone(results: Sequence[clone.CloneResult], *, dry_run: bool) -> bool:
    """Print what clone did to each repository; tell whether none failed."""
    label = "[dry-run] " if dry_run else ""
    for result in results:
        match result.action:
            case clone.CloneAction.CLONED:
                did = "Would clone" if dry_run else "Cloned"
                say(Text.assemble(label, marked(Mark.OK, f"{did} {result.name}")))
            case clone.CloneAction.FETCHED:
                did = "Would fetch" if dry_run else "Fetched"
                say(Text.assemble(label, marked(Mark.OK, f"{did} {result.name}")))
            case clone.CloneAction.PRESENT:
                say(marked(Mark.SKIPPED, f"{result.name}: already cloned"))
            case clone.CloneAction.FAILED:
                failure = (
                    output.format_clone_failure(result.failure)
                    if result.failure
                    else ""
                )
                warn(marked(Mark.FAILED, f"{result.name}: {failure}"))
    counts = Counter(result.action for result in results)
    summary = tally(
        [
            (counts[clone.CloneAction.CLONED], "cloned", Mark.OK),
            (counts[clone.CloneAction.FETCHED], "fetched", Mark.OK),
            (counts[clone.CloneAction.FAILED], "failed", Mark.FAILED),
        ],
    )
    say(Text.assemble(label, summary, "."))
    return not counts[clone.CloneAction.FAILED]


# iglootools: ignore=frozen-dataclass the board updates a row in place, under its lock
@dataclass
class _Row:
    """
    One project's line on the board: a spinner while it runs, its mark once done.

    The spinner is kept from one redraw to the next, as it animates from when it was
    first drawn.
    """

    stage: str = "starting"
    pull: int | None = None
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None
    mark: Mark | None = None
    spinner: Spinner = field(default_factory=lambda: Spinner("dots"))


class _Board:
    """Each project's latest event, shared by the worker threads and the renderer."""

    def __init__(self, names: list[str], *, live: bool) -> None:
        self.rows = {name: _Row() for name in names}
        self.live = live
        self.lock = threading.Lock()

    def report(self, name: str, event: adoption.AdoptEvent) -> None:
        with self.lock:
            row = self.rows[name]
            row.stage = adoption_output.format_adopt_event(event)
            row.pull = _event_pull(event) or row.pull
        if not self.live:
            say(f"[{name}] {adoption_output.format_adopt_event(event)}")

    def finish(self, name: str, outcome: adoption.Outcome) -> None:
        with self.lock:
            row = self.rows[name]
            row.stage = (
                f"{adoption_output.format_adopt_result(outcome.result)}: "
                f"{adoption_output.format_adopt_outcome(outcome)}"
            )
            row.pull = outcome.pull_number or row.pull
            row.finished = time.monotonic()
            row.mark = _adopt_mark(outcome)

    def table(self) -> Table:
        table = Table(box=None, pad_edge=False)
        for column in ("project", "stage", "PR", "elapsed"):
            table.add_column(column, no_wrap=column != "stage")
        with self.lock:
            for name, row in self.rows.items():
                seconds = int((row.finished or time.monotonic()) - row.started)
                table.add_row(
                    _board_project(name, row),
                    Text(row.stage)
                    if row.mark is None
                    else styled(row.stage, row.mark),
                    f"#{row.pull}" if row.pull is not None else "",
                    f"{seconds // 60}:{seconds % 60:02d}",
                )
        return table


def _event_pull(event: adoption.AdoptEvent) -> int | None:
    """Return the pull request an adopt event names, if any."""
    match event:
        case events.Opened() | merge.Waiting():
            return event.pull
        case (
            events.Branched()
            | events.Pushed()
            | adoption.FileChanged()
            | adoption.FileAdded()
            | adoption.Locking()
            | adoption.FastForwarded()
        ):
            return None


def _board_project(name: str, row: _Row) -> Spinner | Text:
    """Return the project's cell: its spinner while it runs, then its mark."""
    if row.mark is None:
        row.spinner.update(text=Text(name))
        return row.spinner
    return marked(row.mark, name)


def _adopt_mark(outcome: adoption.Outcome) -> Mark:
    """Return the mark of how an adopt ended: refused failed, a release reached ok."""
    match outcome.result:
        case adoption.Result.REFUSED:
            return Mark.FAILED
        case adoption.Result.OPENED:
            return Mark.WARNING
        case adoption.Result.MERGED | adoption.Result.UP_TO_DATE:
            return Mark.OK


@app.command("adopt-common")
def adopt_common_cmd(
    ctx: typer.Context,
    version: Annotated[str | None, adoption_cli.ADOPTED_VERSION_ARGUMENT] = None,
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="Adopt only this project; repeat."),
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option("--exclude", help="Leave this project out; repeat."),
    ] = None,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    no_merge: Annotated[
        bool,
        typer.Option("--no-merge", help="Open the pull requests, do not merge them."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Check and plan, change nothing."),
    ] = False,
    skip_plugin: Annotated[bool, adoption_cli.SKIP_PLUGIN_OPTION] = False,
    latest: Annotated[bool, adoption_cli.LATEST_OPTION] = False,
    keep_worktree: Annotated[bool, adoption_cli.KEEP_WORKTREE_OPTION] = False,
    skip_fast_forward: Annotated[bool, adoption_cli.SKIP_FAST_FORWARD_OPTION] = False,
) -> None:
    """
    Move every project of the workspace to a release of iglootools/common, at once.

    Also puts the workspace's own iglootools on the release, as workspace sync does
    for the newest. Takes every checked-out project that pins common, common itself
    aside (narrowed by
    --only and --exclude), fails when a repository of the organization pins common but
    has no checkout in the workspace,
    and checks that every project's origin is reachable without a prompt before
    changing any. Then adopts them all at once, as `repo adopt-common` does, each in a
    temporary worktree, so the checkouts are left to whoever works in them; summarises
    what merged, and updates the Claude Code plugin in each project on the release that
    enables it. Safe to run again: each project picks up where it stopped.
    """
    workplace = adoption.Workplace(
        keep_worktree=keep_worktree,
        skip_fast_forward=skip_fast_forward,
    )
    ensure(ctx, requirements.COMMON)
    session = _session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    github, workspace = session.github, session.workspace
    version = adoption_cli.adopted_version_or_exit(github, version, latest=latest)
    try:
        with spinning("Finding the projects that pin iglootools/common"):
            sha = pins.tag_commit(github, version)
            found = everywhere.discover(workspace, session.repositories)
            selected, left_out = everywhere.select(
                found.projects,
                only or [],
                exclude or [],
            )
            unchecked = everywhere.find_unchecked(
                github,
                [r for r in found.not_checked_out if r.name not in (exclude or [])],
            )
    except everywhere.SelectionError as error:
        warn(f"{adoption_output.format_selection_error(error)}.")
        raise typer.Exit(2) from None
    except GitHubError as error:
        warn(f"{error.detail}")
        raise typer.Exit(1) from None
    _report_skips([*found.skipped, *left_out], unchecked.passed_over)
    _stop_if_blocked(_blockers(workspace, unchecked.missing, selected))
    projects_ok = _adopt_projects(
        github,
        selected,
        version,
        sha,
        merge_it=not no_merge,
        skip_plugin=skip_plugin,
        workplace=workplace,
        dry_run=dry_run,
    )
    setup = _set_up_workspace(
        session.workspace,
        session.github,
        version=version,
        dry_run=dry_run,
    )
    _print_setup(setup, dry_run=dry_run)
    if not projects_ok or setup.problems:
        raise typer.Exit(1)


def _adopt_projects(
    github: GitHub,
    selected: list[everywhere.Project],
    version: str,
    sha: str,
    *,
    merge_it: bool,
    skip_plugin: bool,
    workplace: adoption.Workplace,
    dry_run: bool,
) -> bool:
    """Adopt *version* in every selected project, or preview it; tell if all did."""
    if not selected:
        say("No project to adopt.")
        return True
    if dry_run:
        _preview_all(
            github,
            selected,
            version,
            sha,
            merge_it=merge_it,
            skip_plugin=skip_plugin,
            workplace=workplace,
        )
        return True
    outcomes = _run_everywhere(
        github,
        selected,
        version,
        sha,
        merge_it=merge_it,
        workplace=workplace,
    )
    return _report_all(selected, outcomes, version, skip_plugin=skip_plugin)


def _report_skips(
    local: Sequence[everywhere.Skipped],
    remote: Sequence[everywhere.Skipped],
) -> None:
    """
    Say which checkouts are passed over, and warn of each repository not checked out.

    A repository with no checkout is warned of, so that one meant to pin common but
    missing the preset is seen rather than silently left on its old release.
    """
    for item in local:
        say(
            marked(
                Mark.SKIPPED,
                f"Skipping {item.name}: {adoption_output.format_skipped(item)}.",
            ),
        )
    for item in remote:
        warn(
            marked(
                Mark.WARNING,
                f"Skipping {item.name}: {adoption_output.format_skipped(item)}.",
            ),
        )


def _stop_if_blocked(blocked: list[str]) -> None:
    if blocked:
        for issue in blocked:
            warn(marked(Mark.FAILED, issue))
        warn("Nothing was changed.")
        raise typer.Exit(1)


def _blockers(
    workspace: Path,
    missing: list[str],
    selected: list[everywhere.Project],
) -> list[str]:
    """
    List what stops adopt-common from changing anything.

    That is each repository that pins common but has no checkout, and each problem in
    a selected project.
    """
    return [
        *(
            f"{name}: pins common on GitHub, but has no checkout in {workspace}; "
            "clone it, or pass --exclude"
            for name in missing
        ),
        *(
            f"{p.name}: {adoption_output.format_project_problem(issue)}"
            for p in selected
            for issue in everywhere.problems(p)
        ),
    ]


def _preview_all(
    github: GitHub,
    selected: list[everywhere.Project],
    version: str,
    sha: str,
    *,
    merge_it: bool,
    skip_plugin: bool,
    workplace: adoption.Workplace,
) -> None:
    for p in selected:
        found = adoption.plan(p.root, version, sha)
        try:
            update_plugin = not skip_plugin and plugin.is_enabled(p.root)
        except plugin.PluginError as error:
            warn(f"[{p.name}] {claude_output.format_plugin_error(error)}")
            update_plugin = False
        for line in adoption_output.format_adopt_preview(
            adoption.preview(
                p.root,
                github,
                p.repository,
                found,
                merge_it=merge_it,
                update_plugin=update_plugin,
                workplace=workplace,
            ),
        ):
            say(f"[dry-run] [{p.name}] {line}")


def _summarise(
    selected: list[everywhere.Project],
    outcomes: dict[str, adoption.Outcome],
) -> None:
    say("")
    for p in selected:
        outcome = outcomes[p.name]
        where = f" #{outcome.pull_number}" if outcome.pull_number is not None else ""
        line = marked(
            _adopt_mark(outcome),
            f"{p.name}{where}: {adoption_output.format_adopt_result(outcome.result)}, "
            f"{adoption_output.format_adopt_outcome(outcome)}",
        )
        (say if outcome.succeeded else warn)(line)


def _run_everywhere(
    github: GitHub,
    projects: list[everywhere.Project],
    version: str,
    sha: str,
    *,
    merge_it: bool,
    workplace: adoption.Workplace,
) -> dict[str, adoption.Outcome]:
    console = Console(highlight=False)
    board = _Board([p.name for p in projects], live=console.is_terminal)
    stop = threading.Event()

    def adopt_one(
        project: everywhere.Project,
        report: adoption.Report,
        sleep: Callable[[float], None],
        push_guard: AbstractContextManager[object],
    ) -> adoption.Outcome:
        outcome = adoption.adopt(
            project.root,
            github,
            project.repository,
            version,
            sha,
            merge_it=merge_it,
            report=report,
            sleep=sleep,
            now=time.monotonic,
            push_guard=push_guard,
            workplace=workplace,
        )
        board.finish(project.name, outcome)
        return outcome

    if not board.live:
        return everywhere.run_all(projects, adopt_one, report=board.report, stop=stop)
    with Live(get_renderable=board.table, console=console, refresh_per_second=2):
        return everywhere.run_all(projects, adopt_one, report=board.report, stop=stop)


def _report_all(
    selected: list[everywhere.Project],
    outcomes: dict[str, adoption.Outcome],
    version: str,
    *,
    skip_plugin: bool,
) -> bool:
    """
    Summarise each outcome, then update the plugin in each project on the release.

    Tell whether every project adopted and every plugin update worked.
    """
    _summarise(selected, outcomes)
    on_release = [(p.name, p.root) for p in selected if outcomes[p.name].on_release]
    plugins_ok = skip_plugin or adoption_cli.update_plugins(on_release, version)
    return plugins_ok and all(outcome.succeeded for outcome in outcomes.values())


@app.command("github-settings")
def github_settings_cmd(
    ctx: typer.Context,
    *,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    audit: Annotated[bool, github_cli.AUDIT_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Apply the GitHub settings every iglootools repository shares, to every one.

    As repo github-settings does for one repository, across the organization: reads
    every repository first, and changes none unless all could be read, then applies the
    fixes one repository after the other. Needs admin on every repository. With
    --dry-run, changes nothing and fails if any setting differs anywhere; --audit also
    prints the gh commands that would apply the fixes.
    """
    session = _session(
        ctx,
        cache_ttl=cache_ttl,
        refresh=refresh,
        announce=warn if output == OutputFormat.JSON else say,
    )
    with progress(
        "Reading the GitHub settings",
        [r.name for r in session.repositories],
    ) as done:
        reviewed = parallel.each(
            session.repositories,
            lambda found: settings.review(session.github, found.repository),
            on_done=lambda found, _: done(found.name),
        )
    organization = settings.check_organization(session.github, ORGANIZATION)
    if not github_cli.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=session.github,
    ):
        raise typer.Exit(1)
