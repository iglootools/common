"""The wording of the dependency update pull requests, for the CLI modules to print."""

from collections.abc import Sequence

from iglootools.pullrequests.dependencies.everywhere import CONFIG, LookupSkipReason
from iglootools.pullrequests.dependencies.lookup import (
    ProposedUpdate,
    RenovateFailureKind,
)
from iglootools.pullrequests.dependencies.updates import Update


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


def format_proposed(updates: Sequence[ProposedUpdate]) -> str:
    """Return a line per update Renovate would propose, in aligned columns."""
    if not updates:
        return "No updates."
    rows = [
        (
            update.manager,
            update.package_file,
            update.dependency,
            update.current_version,
            ", ".join(update.proposed_versions),
        )
        for update in updates
    ]
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    return "\n".join(
        "  ".join(
            cell.ljust(width) for cell, width in zip(row, widths, strict=True)
        ).rstrip()
        for row in rows
    )


def format_skip(reason: LookupSkipReason) -> str:
    """Return why there was nothing to look up in a repository."""
    match reason:
        case LookupSkipReason.NOT_CLONED:
            return "not cloned"
        case LookupSkipReason.NO_CONFIG:
            return f"has no {CONFIG}"


def format_failure(kind: RenovateFailureKind) -> str:
    """Return why Renovate could not look the updates up, and what to do."""
    match kind:
        case RenovateFailureKind.COMMAND_FAILED:
            return "Renovate failed; its output is above."
        case RenovateFailureKind.NO_PACKAGE_FILE:
            return (
                "Renovate read no package file, as when it rejects renovate.json."
                " Run `iglootools repo checks lint renovate-config`, or this again with"
                " LOG_LEVEL=debug."
            )
