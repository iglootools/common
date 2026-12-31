"""The `iglootools workspace adopt-common` command, and its live board."""

import threading
import time
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.live import Live

from iglootools import pins, rules
from iglootools.adoption import (
    adopt as adoption,
    adopt_all as everywhere,
    cliwiring as adoption_wiring,
    events as adoption_events,
    outcome as adoption_outcome,
    output as adoption_output,
    planning,
    preview,
)
from iglootools.claude import output as claude_output, plugin
from iglootools.cliwiring.console import Mark, marked, say, spinning, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, tool_runner
from iglootools.github.client import GitHub, GitHubError
from iglootools.github.repositories import DEFAULT_MAX_AGE
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.versions import CommitSha, Version
from iglootools.workspace.cli.adoptboard import Board, adopt_mark
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import (
    CACHE_TTL_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cli.session import start_session
from iglootools.workspace.cli.setup import print_setup, set_up_workspace


@app.command("adopt-common", epilog=rules_epilog(rules.ADOPT_COMMON))
def adopt_common_cmd(
    ctx: typer.Context,
    version: Annotated[str | None, adoption_wiring.ADOPTED_VERSION_ARGUMENT] = None,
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
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    github, workspace = session.github, session.workspace
    release = adoption_wiring.adopted_version_or_exit(github, version, latest=latest)
    try:
        with spinning("Finding the projects that pin iglootools/common"):
            sha = pins.tag_commit(github, release)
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
        release,
        sha,
        merge_it=not no_merge,
        skip_plugin=skip_plugin,
        workplace=workplace,
        dry_run=dry_run,
    )
    setup = set_up_workspace(
        session.workspace,
        session.github,
        version=release,
        dry_run=dry_run,
    )
    print_setup(setup, dry_run=dry_run)
    if not projects_ok or setup.problems:
        raise typer.Exit(1)


def _adopt_projects(
    github: GitHub,
    selected: list[everywhere.Project],
    version: Version,
    sha: CommitSha,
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
    version: Version,
    sha: CommitSha,
    *,
    merge_it: bool,
    skip_plugin: bool,
    workplace: adoption.Workplace,
) -> None:
    for p in selected:
        found = planning.plan(p.root, version, sha)
        try:
            update_plugin = not skip_plugin and plugin.is_enabled(p.root)
        except plugin.PluginError as error:
            warn(f"[{p.name}] {claude_output.format_plugin_error(error)}")
            update_plugin = False
        for line in adoption_output.format_adopt_preview(
            preview.preview(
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
    outcomes: dict[str, adoption_outcome.Outcome],
) -> None:
    say("")
    for p in selected:
        outcome = outcomes[p.name]
        where = f" #{outcome.pull_number}" if outcome.pull_number is not None else ""
        line = marked(
            adopt_mark(outcome),
            f"{p.name}{where}: {adoption_output.format_adopt_result(outcome.result)}, "
            f"{adoption_output.format_adopt_outcome(outcome)}",
        )
        (say if outcome.succeeded else warn)(line)


def _run_everywhere(
    github: GitHub,
    projects: list[everywhere.Project],
    version: Version,
    sha: CommitSha,
    *,
    merge_it: bool,
    workplace: adoption.Workplace,
) -> dict[str, adoption_outcome.Outcome]:
    console = Console(highlight=False)
    board = Board([p.name for p in projects], live=console.is_terminal)
    stop = threading.Event()

    def adopt_one(
        project: everywhere.Project,
        report: adoption_events.Report,
        sleep: Callable[[float], None],
        push_guard: AbstractContextManager[object],
    ) -> adoption_outcome.Outcome:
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
            run_command=tool_runner(),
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
    outcomes: dict[str, adoption_outcome.Outcome],
    version: Version,
    *,
    skip_plugin: bool,
) -> bool:
    """
    Summarise each outcome, then update the plugin in each project on the release.

    Tell whether every project adopted and every plugin update worked.
    """
    _summarise(selected, outcomes)
    on_release = [(p.name, p.root) for p in selected if outcomes[p.name].on_release]
    plugins_ok = skip_plugin or adoption_wiring.update_plugins(on_release, version)
    return plugins_ok and all(outcome.succeeded for outcome in outcomes.values())
