"""What repo renovate and workspace renovate share: listing, printing and merging."""

import dataclasses
import json
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from iglootools.cliwiring.console import (
    Mark,
    OutputFormat,
    emit,
    marked,
    say,
    styled,
    warn,
)
from iglootools.foundation import parallel
from iglootools.pullrequests import merge, output as pulls_output, verdict
from iglootools.pullrequests.dependencies import output as dependencies_output, renovate
from iglootools.services.github.client import GitHub, GitHubError
from iglootools.services.github.ratelimit import RateLimitPause
from iglootools.services.github.repositories import (
    OrganizationRepository,
)

MERGE_OPTION = typer.Option(
    "--merge",
    help="Merge each one once its checks pass, as merge-when-green does, waiting when"
    " GitHub's rate limit is used up.",
)


def renovate_pulls(
    github: GitHub,
    repository: OrganizationRepository,
) -> tuple[list[renovate.RenovatePull], renovate.Unread | None]:
    """
    Return *repository*'s open Renovate and Dependabot pull requests.

    Or why they are unreadable, in place of them.
    """
    try:
        return renovate.find_pulls(github, repository), None
    except GitHubError as error:
        return [], renovate.Unread(repository.name, error)


def every_renovate_pull(
    github: GitHub,
    repositories: Sequence[OrganizationRepository],
    *,
    stop: threading.Event,
    on_done: Callable[[str], None],
) -> tuple[list[renovate.RenovatePull], list[renovate.Unread]]:
    """
    Return the pull requests of *repositories*, read at once, and what was unreadable.

    Calls *on_done* with the name of each repository read. Ctrl-C sets *stop*, which
    ends a wait for GitHub's rate limit, and aborts the command.
    """

    def read(
        repository: OrganizationRepository,
        _sleep: parallel.Sleep,
    ) -> tuple[list[renovate.RenovatePull], renovate.Unread | None]:
        result = renovate_pulls(github, repository)
        on_done(repository.name)
        return result

    try:
        found = parallel.each_interruptible(repositories, read, stop=stop)
    except parallel.CancelledError as error:
        raise typer.Abort from error
    if stop.is_set():
        # Interrupted while nothing waited: every repository was read all the same.
        raise typer.Abort
    return (
        [pull for pulls, _ in found for pull in pulls],
        [unread for _, unread in found if unread is not None],
    )


def _pull_name(pull: renovate.RenovatePull) -> str:
    """Name a pull request as `<repository>#<number>`."""
    return f"{pull.repository.name}#{pull.number}"


def _verdict_text(pull: renovate.RenovatePull) -> Text:
    """Return what merge-when-green would do next, coloured by how well it goes."""
    if pull.verdict is None:
        return styled("not assessed", Mark.FAILED)
    mark = {
        verdict.Action.MERGE: Mark.OK,
        verdict.Action.WAIT: Mark.WARNING,
        verdict.Action.REFUSE: Mark.FAILED,
        verdict.Action.DONE: Mark.SKIPPED,
    }[pull.verdict.action]
    reason = pulls_output.format_verdict(pull.verdict)
    return styled(f"{pull.verdict.action}: {reason}", mark)


def _pull_json(pull: renovate.RenovatePull) -> dict[str, object]:
    """Return a dependency update pull request as the JSON output names its fields."""
    return {
        "repository": pull.repository.name,
        "number": pull.number,
        "title": pull.title,
        "updates": [dataclasses.asdict(update) for update in pull.updates],
        "action": str(pull.verdict.action) if pull.verdict else None,
        "reason": pulls_output.format_verdict(pull.verdict) if pull.verdict else None,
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


def _print_pulls(pulls: Sequence[renovate.RenovatePull], file: Path | None) -> None:
    """Print the pull requests, what they update and their verdicts."""
    if not pulls:
        emit("No open Renovate or Dependabot pull request.", file)
        return
    table = Table()
    table.add_column("pull request", no_wrap=True)
    table.add_column("title")
    table.add_column("next")
    for pull in pulls:
        table.add_row(Text(_pull_name(pull)), _pull_text(pull), _verdict_text(pull))
    if file is None:
        Console(highlight=False).print(table)
    else:
        with file.open("w", encoding="utf-8") as handle:
            Console(file=handle, highlight=False, width=200).print(table)


def _merge_pulls(
    github: GitHub,
    pulls: Sequence[renovate.RenovatePull],
    *,
    dry_run: bool,
    announce: Callable[[str | Text], None],
    stop: threading.Event,
    pause: RateLimitPause,
) -> bool:
    """
    Merge each pull request not refused, by repository; tell whether all merged.

    *announce* prints what becomes of each: say, or warn beside a JSON result. The time
    *pause* spends on GitHub's rate limit does not count towards the checks' timeout.
    """
    chosen = [pull for pull in pulls if pull.mergeable]
    for pull in pulls:
        if not pull.mergeable and pull.verdict is not None:
            announce(
                marked(
                    Mark.SKIPPED,
                    f"Leaving {_pull_name(pull)}: "
                    f"{pulls_output.format_verdict(pull.verdict)}.",
                ),
            )
    if dry_run:
        for pull in chosen:
            announce(f"[dry-run] Would merge {_pull_name(pull)} once its checks pass.")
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
                now=lambda: time.monotonic() - pause.paused().total_seconds(),
                report=lambda pull: (
                    lambda event: announce(
                        f"[{_pull_name(pull)}] {pulls_output.format_event(event)}",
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
            stop=stop,
        )
        for result in group
    ]
    for pull, outcome in results:
        match outcome:
            case merge.Outcome(merged=True):
                announce(marked(Mark.OK, f"{_pull_name(pull)}: merged."))
            case merge.Outcome():
                reason = pulls_output.format_merge_outcome(outcome)
                warn(marked(Mark.FAILED, f"{_pull_name(pull)}: not merged, {reason}."))
            case GitHubError():
                warn(
                    marked(
                        Mark.FAILED,
                        f"{_pull_name(pull)}: not merged, {outcome.detail}.",
                    ),
                )
            case parallel.CancelledError():
                warn(
                    marked(
                        Mark.FAILED,
                        f"{_pull_name(pull)}: not merged, "
                        "interrupted; run again to resume.",
                    ),
                )
    return all(
        isinstance(outcome, merge.Outcome) and outcome.merged for _, outcome in results
    )


def finish_renovate(
    github: GitHub,
    pulls: Sequence[renovate.RenovatePull],
    problems: Sequence[renovate.Unread],
    *,
    merge_them: bool,
    dry_run: bool,
    output: OutputFormat,
    file: Path | None,
    stop: threading.Event,
    pause: RateLimitPause,
) -> bool:
    """
    Print the pull requests read, warn of *problems*, and merge if *merge_them*.

    Tell whether every one could be read, and was merged when it was to be. *stop* and
    *pause* are those *github* waits with.
    """
    match output:
        case OutputFormat.JSON:
            emit(json.dumps([_pull_json(pull) for pull in pulls], indent=2), file)
        case OutputFormat.HUMAN if pulls or not problems:
            _print_pulls(pulls, file)
        case OutputFormat.HUMAN:
            pass  # "none open" would be a guess: the warnings say what was not read
    unread = [
        *problems,
        *(renovate.Unread(_pull_name(p), p.error) for p in pulls if p.error),
    ]
    for line in dependencies_output.format_unread(unread, now=datetime.now(UTC)):
        warn(marked(Mark.FAILED, line))
    merged = not merge_them or _merge_pulls(
        github,
        pulls,
        dry_run=dry_run,
        announce=warn if output is OutputFormat.JSON else say,
        stop=stop,
        pause=pause,
    )
    return merged and not unread
