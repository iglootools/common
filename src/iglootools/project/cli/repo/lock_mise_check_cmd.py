"""The `iglootools repo project lock-mise-check` command: what `lint lock-mise` runs."""

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.invocation import invocation
from iglootools.project import lockcheck


def lock_mise_check_cmd(ctx: typer.Context) -> None:
    """
    Fail if the staged mise.lock is not what `mise lock` makes of the staged mise.toml.

    Regenerates in a scratch directory, so nothing in the project changes. Stage your
    mise.toml and mise.lock first: the check reads them from the git index.
    """
    try:
        comparison = lockcheck.compare(invocation(ctx).root)
    except lockcheck.LockCheckError as error:
        match error.kind:
            case lockcheck.LockCheckErrorKind.NOT_STAGED:
                warn(
                    f"{error.detail} is not in the git index. Stage it with `git add`.",
                )
            case lockcheck.LockCheckErrorKind.MISE_LOCK_FAILED:
                warn(f"mise lock failed:\n{error.detail}")
        raise typer.Exit(1) from None
    if not comparison.up_to_date:
        warn("".join(comparison.diff()).rstrip("\n"))
        warn("mise.lock is out of date. Run `mise lock` and commit the result.")
        raise typer.Exit(1)
    say("mise.lock is up to date.")
