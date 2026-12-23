"""The wording of the dependency update pull requests, for the CLI modules to print."""

from collections.abc import Sequence

from iglootools.dependencies.updates import Update


def format_update(update: Update) -> str:
    """Return a dependency update as one line: its package, versions and size."""
    size = "" if update.update_type is None else f" ({update.update_type})"
    return f"{update.package} {update.from_version} → {update.to_version}{size}"


def format_updates(updates: Sequence[Update], *, limit: int) -> list[str]:
    """
    Return a line per update, *limit* lines at most.

    Past the limit, the last line says how many are left out, so a pull request that
    updates everything at once does not stretch the table. It never says "1 more":
    that line would take the place of the update itself.
    """
    if len(updates) <= limit:
        return [format_update(update) for update in updates]
    shown = updates[: limit - 1]
    return [
        *(format_update(update) for update in shown),
        f"… and {len(updates) - len(shown)} more",
    ]
