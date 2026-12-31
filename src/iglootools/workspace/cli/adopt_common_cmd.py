"""The `iglootools workspace adopt-common` command, and its live board."""

import threading
import time
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.live import Live
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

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
from iglootools.cliwiring.console import Mark, marked, say, spinning, styled, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import DRY_RUN_OPTION, tool_runner
from iglootools.github.client import GitHub, GitHubError
from iglootools.github.repositories import DEFAULT_MAX_AGE
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.pullrequests import events, watch
from iglootools.versions import CommitSha, Version
from iglootools.workspace.cli.app import app
from iglootools.workspace.cli.options import (
    CACHE_TTL_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cli.session import start_session
from iglootools.workspace.cli.setup import print_setup, set_up_workspace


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

    def report(self, name: str, event: adoption_events.AdoptEvent) -> None:
        with self.lock:
            row = self.rows[name]
            row.stage = adoption_output.format_adopt_event(event)
            row.pull = _event_pull(event) or row.pull
        if not self.live:
            say(f"[{name}] {adoption_output.format_adopt_event(event)}")

    def finish(self, name: str, outcome: adoption_outcome.Outcome) -> None:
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


def _event_pull(event: adoption_events.AdoptEvent) -> int | None:
    """Return the pull request an adopt event names, if any."""
    match event:
        case events.Opened() | watch.Waiting():
            return event.pull
        case (
            events.Branched()
            | events.Pushed()
            | adoption_events.FileChanged()
            | adoption_events.FileAdded()
            | adoption_events.FileFixed()
            | adoption_events.ConfigMoved()
            | adoption_events.Locking()
            | adoption_events.Finishing()
            | adoption_events.FinishingFailed()
            | adoption_events.FastForwarded()
        ):
            return None


def _board_project(name: str, row: _Row) -> Spinner | Text:
    """Return the project's cell: its spinner while it runs, then its mark."""
    if row.mark is None:
        row.spinner.update(text=Text(name))
        return row.spinner
    return marked(row.mark, name)


def _adopt_mark(outcome: adoption_outcome.Outcome) -> Mark:
    """Return the mark of how an adopt ended: refused failed, a release reached ok."""
    match outcome.result:
        case adoption_outcome.Result.REFUSED:
            return Mark.FAILED
        case adoption_outcome.Result.OPENED:
            return Mark.WARNING
        case adoption_outcome.Result.MERGED | adoption_outcome.Result.UP_TO_DATE:
            return Mark.OK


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
            _adopt_mark(outcome),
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
    board = _Board([p.name for p in projects], live=console.is_terminal)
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
