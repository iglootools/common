"""Groups of commands inside a scope: `iglootools <scope> <group> <command>`."""

import typer


def add_group(
    scope: typer.Typer,
    name: str,
    about: str,
    *,
    hidden: bool = False,
) -> typer.Typer:
    """Return a new group called *name* in *scope*, whose help is *about*."""
    group = typer.Typer(help=about, no_args_is_help=True)
    scope.add_typer(group, name=name, hidden=hidden)
    return group
