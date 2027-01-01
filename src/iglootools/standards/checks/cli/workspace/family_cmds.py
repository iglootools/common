"""The commands that run a family of checks, or preflight, in every project."""

import shlex
from collections.abc import Callable, Sequence
from typing import Annotated

import typer

from iglootools.cliwiring.invocation import DRY_RUN_OPTION, tool_runner
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.standards.checks import launch
from iglootools.workspace.cliwiring.options import (
    CACHE_TTL_OPTION,
    JOBS_OPTION,
    REFRESH_OPTION,
)
from iglootools.workspace.cliwiring.running import run_everywhere


def preflight_cmd(
    ctx: typer.Context,
    *,
    quick: Annotated[
        bool,
        typer.Option("--quick", help="Run the lints and the quick tests only."),
    ] = False,
    cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
    refresh: Annotated[bool, REFRESH_OPTION] = False,
    jobs: Annotated[int, JOBS_OPTION] = 0,
    dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
) -> None:
    """
    Run every lint and test CI runs in every project, or --quick the quick ones.

    Each project runs `iglootools repo checks preflight` through the iglootools it
    locks; arguments after the options go to it. Run it before review of a change made
    in several projects at once, and with --quick before each commit of one.
    """
    _run_own(
        ctx,
        ["preflight", *(["--quick"] if quick else []), *ctx.args],
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


def _run_own(
    ctx: typer.Context,
    args: Sequence[str],
    *,
    check: str | None = None,
    cache_ttl: str,
    refresh: bool,
    jobs: int,
    dry_run: bool,
) -> None:
    """
    Run `iglootools repo checks` with *args* in every project.

    Each project runs `iglootools repo checks preflight` through the iglootools it
    locks.
    """
    run_everywhere(
        ctx,
        shlex.join(["iglootools", "repo", "checks", *args]),
        launch.checks_launch(args, run=tool_runner(), check=check),
        cache_ttl=cache_ttl,
        refresh=refresh,
        jobs=jobs,
        dry_run=dry_run,
    )


CHECK_ARGUMENT = typer.Argument(
    help="One check or group of the family, as `repo checks lint --list` names it"
    " (`types`); every one without.",
    show_default=False,
)


FAMILIES = {
    "lint": "Run every project's lints, or one check or group of them.",
    "fmt": "Format every project's files, or with one formatter.",
    "gen": "Regenerate what every project generates, or one generator.",
    "lock": "Regenerate every project's lock files, or one of them.",
    "test": "Run every project's tests, or one suite.",
}
"""Each family of checks every project can run, and what its command does."""


def build_family_command(family: str) -> Callable[..., None]:
    """Return the command that runs *family*, or one check of it, in every project."""

    def command(
        ctx: typer.Context,
        check: Annotated[str | None, CHECK_ARGUMENT] = None,
        *,
        cache_ttl: Annotated[str, CACHE_TTL_OPTION] = DEFAULT_MAX_AGE,
        refresh: Annotated[bool, REFRESH_OPTION] = False,
        jobs: Annotated[int, JOBS_OPTION] = 0,
        dry_run: Annotated[bool, DRY_RUN_OPTION] = False,
    ) -> None:
        _run_own(
            ctx,
            [family, *([check] if check is not None else []), *ctx.args],
            check=check,
            cache_ttl=cache_ttl,
            refresh=refresh,
            jobs=jobs,
            dry_run=dry_run,
        )

    return command


def format_family_help(family: str) -> str:
    """Return the help of the command that runs *family* in every project."""
    return (
        f"{FAMILIES[family]}\n\nRuns `iglootools repo checks {family}`, or only the"
        " check named, in each project, through the iglootools it locks, so each"
        " project runs the checks of the release it pins. A project without the"
        " check, or without iglootools, is skipped."
    )
