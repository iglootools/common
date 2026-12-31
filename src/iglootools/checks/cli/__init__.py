"""
The `iglootools repo` commands that run the checks.

lint, fmt, gen, lock, test and preflight, plus `mise-tasks`, which generates their
mise aliases, and `checks`, which lists them all with the files each reads. They have no
Typer app of their own: `iglootools.repo.cli.composed` registers them.
"""
