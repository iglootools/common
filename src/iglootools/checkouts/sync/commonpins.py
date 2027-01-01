"""Compare a project's pins on iglootools/common with its newest release."""

from pathlib import Path

from iglootools.checkouts.sync.model import SyncWarning, SyncWarningKind
from iglootools.commonpins import commonreleases, references
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import Version, parse_version
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.tools.git import local


def check_common_pins(
    path: Path,
    repository: OrganizationRepository,
    newest: Version | None,
    *,
    run: Run = capture,
) -> list[SyncWarning]:
    """
    Return what is wrong with the pins on common in the checkout at *path*.

    That is what lint-common-pins finds, or a release older than *newest*, unless that
    is None. Checks nothing unless the checkout is at origin's default branch: on
    another commit, such as a branch started before the last adoption, the pins are not
    the project's current ones. Common itself is skipped, since it pins nothing of
    itself. Raises GitStepError when git cannot say which commit is checked out.
    """
    if repository.repository == commonreleases.COMMON:
        return []
    head, current = (
        local.git(path, "rev-parse", ref, run=run).strip()
        for ref in ("HEAD", f"origin/{repository.default_branch}")
    )
    if head != current:
        return []
    linted = references.lint(path, run=run)
    if linted.issues:
        return [SyncWarning(SyncWarningKind.COMMON_PINS_WRONG)]
    if not linted.count or newest is None:
        return []
    pinned = parse_version(linted.release)
    if pinned >= newest:
        return []
    return [SyncWarning(SyncWarningKind.COMMON_OUTDATED, pinned=pinned, newest=newest)]
