"""The `iglootools repo lint-common-pins` command."""

import typer

from iglootools.cliwiring.console import Mark, marked, say, warn
from iglootools.cliwiring.invocation import invocation
from iglootools.pins import references
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure


def lint_common_pins_cmd(ctx: typer.Context) -> None:
    """
    Fail when the project's pins on iglootools/common disagree or adopt would miss one.

    Finds every pin on common in the files git tracks, spelled any way, and fails when
    `repo adopt-common` would not move one, when two name different releases, when a SHA
    pin lacks its `# vX.Y.Z` comment, or when they disagree with what uv.lock resolved.
    Runs offline, as the `lint-common-pins` task it is named after does in `lint`.
    """
    ensure(ctx, (requirements.GIT,))
    linted = references.lint(invocation(ctx).root)
    for issue in linted.issues:
        warn(marked(Mark.FAILED, issue))
    if linted.issues:
        raise typer.Exit(1)
    if not linted.count:
        say("No pins on iglootools/common.")
        return
    checked = " and uv.lock" if linted.locked else ""
    say(
        marked(
            Mark.OK,
            f"{linted.count} pins on iglootools/common, all at v{linted.release}"
            f"{checked}.",
        ),
    )
