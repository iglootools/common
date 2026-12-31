"""Say what adopting a release would do in a project, changing nothing."""

from dataclasses import dataclass, replace
from enum import StrEnum, auto
from pathlib import Path

from iglootools.adoption.adopt import IN_WORKTREE, Workplace, branch_name
from iglootools.adoption.events import (
    ConfigMoved,
    FileAdded,
    FileChanged,
    FileFixed,
    fixed_files,
)
from iglootools.adoption.planning import Plan, newer_pin
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import Version
from iglootools.project.locks import Lock
from iglootools.pullrequests import pulls
from iglootools.services.github.client import GitHub, Repository
from iglootools.tools.git import worktree


class PreviewKind(StrEnum):
    """Where an adopt would start from, which decides what it would do."""

    ALREADY_MERGED = auto()
    CLOSED_UNMERGED = auto()
    RESUME = auto()
    NEWER_PIN = auto()
    ALREADY_ON_RELEASE = auto()
    CHANGE = auto()


@dataclass(frozen=True)
class Preview:
    """
    What an adopt would do, from the state a run starts from.

    The fields *kind* uses: *pull_number*, the pull request already there
    (ALREADY_MERGED, CLOSED_UNMERGED, RESUME); *newer*, the release already pinned
    (NEWER_PIN); and for CHANGE, *start*, where the branch would come from, *moves*, the
    files it would change or add, as the events a run would report, *locks*, the lock
    files it would regenerate, and *finishing*, the families it would run. *merge_it*,
    *update_plugin* and *workplace* are what the run was asked to do once the pull
    request is open.
    """

    kind: PreviewKind
    version: Version
    branch: str
    merge_it: bool
    update_plugin: bool
    workplace: Workplace
    pull_number: int | None = None
    newer: Version | None = None
    start: worktree.Start = worktree.Start.NEW
    moves: tuple[FileChanged | FileFixed | ConfigMoved | FileAdded, ...] = ()
    locks: tuple[Lock, ...] = ()
    finishing: tuple[str, ...] = ()


def preview(
    root: Path,
    github: GitHub,
    repository: Repository,
    found: Plan,
    *,
    merge_it: bool,
    update_plugin: bool,
    workplace: Workplace = IN_WORKTREE,
    run: Run = capture,
) -> Preview:
    """
    Decide what adopt would do, from the state a run starts from, changing nothing.

    *update_plugin* says whether the plugin would be updated on every path that ends
    on the release.
    """
    branch = branch_name(found.version)
    state, number = pulls.latest_pull(github, repository, branch)
    decided = Preview(
        PreviewKind.CHANGE,
        found.version,
        branch,
        merge_it=merge_it,
        update_plugin=update_plugin,
        workplace=workplace,
        pull_number=number,
    )
    match state:
        case pulls.PullState.MERGED:
            return replace(decided, kind=PreviewKind.ALREADY_MERGED)
        case pulls.PullState.CLOSED:
            return replace(decided, kind=PreviewKind.CLOSED_UNMERGED)
        case pulls.PullState.OPEN:
            return replace(decided, kind=PreviewKind.RESUME)
        case pulls.PullState.NONE:
            pass  # no pull request yet: plan one below
    newer = newer_pin(root, found.version, run=run)
    if newer is not None:
        return replace(decided, kind=PreviewKind.NEWER_PIN, newer=newer)
    start = worktree.read_start(root, branch, run=run)
    if start == worktree.Start.NEW and not found.changed:
        return replace(decided, kind=PreviewKind.ALREADY_ON_RELEASE)
    moves = (
        *(
            FileChanged(path.relative_to(root), rewritten.changed, rewritten.renamed)
            for path, rewritten in found.files.items()
        ),
        *fixed_files(found.fixes),
        *(ConfigMoved(old, new) for old, new in found.configs.items()),
        *(
            FileAdded(path.relative_to(root), addition.kind)
            for path, addition in found.additions.items()
        ),
    )
    return replace(
        decided,
        start=start,
        moves=moves,
        locks=found.locks,
        finishing=found.finishing,
    )
