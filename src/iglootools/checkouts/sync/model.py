"""What sync decides to do to a checkout, and what came of it, as values."""

from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path

from iglootools.checkouts.otherworktrees import OtherWorktree
from iglootools.foundation.versions import Version
from iglootools.pullrequests import prune
from iglootools.services.github.client import GitHubError
from iglootools.tools.git import agentworktrees, worktree
from iglootools.tools.git.local import GitStepError
from iglootools.workspace.clone import CloneFailure


class SyncStepKind(StrEnum):
    """What sync did to a checkout, or would do in a dry run."""

    STASHED = auto()
    SWITCHED = auto()
    FAST_FORWARDED = auto()
    INSTALLED = auto()


@dataclass(frozen=True)
class SyncStep:
    """
    One thing sync did to a checkout, with the fields its kind uses.

    A stash saves the uncommitted changes on *branch*, empty for a detached HEAD at
    *head*, under *message*. A switch goes from *from_branch*, empty for a detached
    HEAD at *head*, to *branch*. Both carry *left*, prune's decision on the branch the
    checkout leaves, None for a detached HEAD. A fast-forward moves *branch*; an
    install runs *commands* in turn.
    """

    kind: SyncStepKind
    branch: str = ""
    from_branch: str = ""
    head: str = ""
    message: str = ""
    left: prune.Decision | None = None
    commands: tuple[tuple[str, ...], ...] = ()


MISE_STEPS = (("mise", "install"), ("mise", "deps", "install"))
"""What brings a checkout's tools, then its dependencies, in line with its files."""


class SyncWarningKind(StrEnum):
    """What sync left alone on purpose, though it is not as sync would leave it."""

    SWITCHED_FROM_UNMERGED = auto()
    STASHED = auto()
    UNCOMMITTED_ON_MERGED = auto()
    COMMON_OUTDATED = auto()
    COMMON_PINS_WRONG = auto()


@dataclass(frozen=True)
class SyncWarning:
    """
    What sync left alone on purpose, or did to someone's work, with its kind's fields.

    *branch* is the branch concerned, empty for a detached HEAD at *head*. A switch
    from unmerged work went to *base*, and *decision* is why prune keeps the branch,
    None when it is no branch. A stash saved the changes on *branch* under *message*,
    and *decision* says whether the branch is deleted. Outdated pins on common are at
    *pinned*, older than its *newest* release.
    """

    kind: SyncWarningKind
    branch: str = ""
    base: str = ""
    head: str = ""
    message: str = ""
    decision: prune.Decision | None = None
    pinned: Version | None = None
    newest: Version | None = None


class SyncProblemKind(StrEnum):
    """What sync could not bring in line, and needs a person."""

    UNCOMMITTED_CHANGES = auto()
    DIVERGED = auto()
    BASE_HAS_CHANGES = auto()
    DIFFERS_FROM_ORIGIN = auto()
    INSTALL_FAILED = auto()


@dataclass(frozen=True)
class SyncProblem:
    """
    What sync could not bring in line, with the fields its kind uses.

    *branch* is the branch concerned, empty for a detached HEAD; *base* the default
    branch a forced sync would stash the uncommitted changes on *branch* to switch to,
    empty when *branch* is the default branch; *checkout* the other checkout whose
    changes kept *branch* from a fast-forward; *command* the install step that failed,
    and *output* the last line it printed.
    """

    kind: SyncProblemKind
    branch: str = ""
    base: str = ""
    checkout: Path | None = None
    command: tuple[str, ...] = ()
    output: str = ""


type SyncFailure = SyncProblem | GitStepError | GitHubError | CloneFailure
"""A problem sync found, or the error of the git, GitHub or fetch step stopping it."""


@dataclass(frozen=True)
class SyncPlan:
    """
    What sync will do to one checkout, decided before it changes anything.

    *steps* are sync's own (a switch, a fast-forward, an install), in the order they
    run, and *fast_forward* how the fast-forward moves the default branch. Pruning
    runs between the fast-forward and the install: *worktrees* decides on each agent's
    worktree, and *deletions* are the merged branches to delete, in turn. *kept* are
    the branches left in place, *warnings* what sync leaves alone on purpose, and
    *problems* what it found that needs a person.
    """

    name: str
    steps: list[SyncStep] = field(default_factory=list[SyncStep])
    fast_forward: worktree.FastForwardPlan | None = None
    worktrees: list[agentworktrees.WorktreeDecision] = field(
        default_factory=list[agentworktrees.WorktreeDecision],
    )
    deletions: list[prune.Deletion] = field(default_factory=list[prune.Deletion])
    kept: list[prune.Decision] = field(default_factory=list[prune.Decision])
    warnings: list[SyncWarning] = field(default_factory=list[SyncWarning])
    problems: list[SyncProblem] = field(default_factory=list[SyncProblem])


@dataclass(frozen=True)
class SyncResult:
    """
    What sync did to one checkout: its plan, and what came of each step.

    *plan* is None when sync stopped before deciding one. *steps* are the plan's
    steps carried out, or all of them in a dry run; *worktrees_pruned* and
    *branches_pruned* what came of pruning, or what it would do; *worktrees* the
    checkout's other worktrees; *pin_warnings* what is wrong with the project's pins on
    common; and *problems* what needs a person, besides the pruning's own: the plan's,
    then what carrying it out met.
    """

    name: str
    plan: SyncPlan | None = None
    steps: list[SyncStep] = field(default_factory=list[SyncStep])
    worktrees_pruned: agentworktrees.WorktreePrune | None = None
    branches_pruned: list[prune.Pruned] = field(default_factory=list[prune.Pruned])
    worktrees: list[OtherWorktree] = field(default_factory=list[OtherWorktree])
    pin_warnings: list[SyncWarning] = field(default_factory=list[SyncWarning])
    problems: list[SyncFailure] = field(default_factory=list[SyncFailure])

    @property
    def kept(self) -> list[prune.Decision]:
        """Return the branches the plan left in place."""
        return self.plan.kept if self.plan else []

    @property
    def warnings(self) -> list[SyncWarning]:
        """
        Return what the plan left alone on purpose, and what the steps did to work.

        A stash, and a switch away from a branch that stays, are warnings once carried
        out, or in a dry run, so one that ran before a failure is still reported. The
        pins on common come last.
        """
        return [
            *(self.plan.warnings if self.plan else []),
            *(
                warning
                for warning in map(_step_warning, self.steps)
                if warning is not None
            ),
            *self.pin_warnings,
        ]


def _step_warning(step: SyncStep) -> SyncWarning | None:
    """Return the warning a stash, or a switch away from unmerged work, makes."""
    match step:
        case SyncStep(kind=SyncStepKind.STASHED):
            return SyncWarning(
                SyncWarningKind.STASHED,
                step.branch,
                head=step.head,
                message=step.message,
                decision=step.left,
            )
        case SyncStep(kind=SyncStepKind.SWITCHED, left=left) if not (
            left and left.delete
        ):
            return SyncWarning(
                SyncWarningKind.SWITCHED_FROM_UNMERGED,
                step.from_branch,
                base=step.branch,
                head=step.head,
                decision=left,
            )
        case _:
            return None
