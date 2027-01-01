"""The options several workspace commands take, and repo's commands too."""

import typer

CACHE_TTL_OPTION = typer.Option(
    "--cache-ttl",
    help="Reuse the cached repository listing while younger than this: 7d, 12h, "
    "30m; 0 lists the repositories again.",
)

REFRESH_OPTION = typer.Option(
    "--refresh",
    help="List the organization's repositories again, ignoring the cache.",
)

JOBS_OPTION = typer.Option(
    "--jobs",
    "-j",
    min=0,
    help="How many projects run at once; 0, the default, runs them all.",
)
