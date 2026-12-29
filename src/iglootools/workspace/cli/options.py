"""The options several workspace commands take, and repo's commands too."""

import typer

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

ADOPT_COMMON_OPTION = typer.Option(
    "--adopt-common",
    help="First move the pins on common to its newest release, as adopt-common does: "
    "through pull requests merged once green.",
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

CACHE_TTL_OPTION = typer.Option(
    "--cache-ttl",
    help="Reuse the cached repository listing while younger than this: 7d, 12h, "
    "30m; 0 lists the repositories again.",
)

REFRESH_OPTION = typer.Option(
    "--refresh",
    help="List the organization's repositories again, ignoring the cache.",
)
