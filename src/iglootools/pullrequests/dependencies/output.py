"""The wording of the dependency update pull requests, for the CLI modules to print."""

from collections.abc import Sequence
from datetime import datetime, tzinfo

from iglootools.pullrequests.dependencies.everywhere import CONFIG, LookupSkipReason
from iglootools.pullrequests.dependencies.lookup import (
    ProposedUpdate,
    RenovateFailureKind,
)
from iglootools.pullrequests.dependencies.renovate import Unread
from iglootools.pullrequests.dependencies.updates import Update
from iglootools.services.github.client import RateLimitedError
from iglootools.services.github.output import format_reset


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


def format_unread(
    unread: Sequence[Unread],
    *,
    now: datetime,
    timezone: tzinfo | None = None,
) -> list[str]:
    """
    Return a line per reason GitHub could not be read, naming all it kept unread.

    One cause, such as a rate limit, usually stops every request at once: a line for
    each would bury it. Times are in *timezone*, this computer's by default.
    """
    resets = {
        item.name: item.error.reset_at
        for item in unread
        if isinstance(item.error, RateLimitedError)
    }
    others = [item for item in unread if item.name not in resets]
    names_by_detail = {
        detail: [item.name for item in others if item.error.detail == detail]
        for detail in dict.fromkeys(item.error.detail for item in others)
    }
    shared = [
        f"{names[0]}: {detail}"
        if len(names) == 1
        else f"{detail}. Not read: {', '.join(names)}."
        for detail, names in names_by_detail.items()
    ]
    if not resets:
        return shared
    reset = format_reset(max(resets.values()), now=now, timezone=timezone)
    limited = (
        f"GitHub's API rate limit is used up until {reset}: run this again then. "
        f"Not read: {', '.join(resets)}."
    )
    return [limited, *shared]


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
