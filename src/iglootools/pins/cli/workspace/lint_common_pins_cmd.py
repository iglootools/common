"""The `iglootools workspace lint-common-pins` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.pins import commonreleases, references
from iglootools.repo import clone
from iglootools.services.github.repositories import DEFAULT_MAX_AGE
from iglootools.workspace import repositories
from iglootools.workspace.cliwiring.options import CACHE_TTL_OPTION, REFRESH_OPTION
from iglootools.workspace.cliwiring.session import start_session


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
    session = start_session(ctx, cache_ttl=cache_ttl, refresh=refresh)
    releases: dict[str, list[str]] = {}
    failed = False
    for repository in session.repositories:
        path = repositories.checkout_path(session.workspace, repository)
        if repository.repository == commonreleases.COMMON:
            # Its pins are the examples its tests and docs give, not pins of its own.
            continue
        if not clone.is_checkout(path):
            say(marked(Mark.SKIPPED, f"{repository.name}: not cloned"))
            continue
        linted = references.lint(path)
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
