"""How adopting a release ended in one project, and why."""

from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation.parallel import CancelledError
from iglootools.foundation.versions import Version
from iglootools.pullrequests.merge import Outcome as MergeOutcome
from iglootools.services.github.client import GitHubError
from iglootools.tools.git import local, worktree


class Result(StrEnum):
    """How an adopt ended."""

    MERGED = auto()
    UP_TO_DATE = auto()
    OPENED = auto()
    REFUSED = auto()


class OutcomeKind(StrEnum):
    """Why an adopt ended as it did."""

    ALREADY_MERGED = auto()
    CLOSED_UNMERGED = auto()
    NEWER_PIN = auto()
    ALREADY_ON_RELEASE = auto()
    NOT_MERGED = auto()
    MERGE_ENDED = auto()
    INTERRUPTED = auto()
    FAILED = auto()


class KeptWorktreeError(RuntimeError):
    """
    A step failed in the adopt's worktree, which was kept at *path* to inspect.

    *error* is the step's failure, also this error's cause.
    """

    def __init__(
        self,
        path: Path,
        error: GitHubError | local.GitStepError | CancelledError,
    ) -> None:
        """Build the error from the kept worktree's path and the step's failure."""
        super().__init__(path)
        self.path = path
        self.error = error


type AdoptFailure = (
    GitHubError | local.GitStepError | CancelledError | KeptWorktreeError
)
"""An error that ended one project's adopt, kept with its kind and fields."""


@dataclass(frozen=True)
class Outcome:
    """
    How an adopt ended, why, and the pull request it worked on, if any.

    The fields *kind* uses: *version*, the newer release pinned (NEWER_PIN) or the one
    adopted (ALREADY_ON_RELEASE); *branch*, the closed pull request's (CLOSED_UNMERGED);
    *merge*, how merge-when-green ended (MERGE_ENDED), and *base* and *fast_forward*,
    what became of the default branch after it merged, when that was tried; *error*,
    what stopped it (INTERRUPTED, FAILED).
    """

    result: Result
    kind: OutcomeKind
    pull_number: int | None = None
    version: Version | None = None
    branch: str = ""
    merge: MergeOutcome | None = None
    base: str = ""
    fast_forward: worktree.FastForward | local.GitStepError | None = None
    error: AdoptFailure | None = None

    @property
    def succeeded(self) -> bool:
        """Tell whether the adopt ended in anything but a refusal."""
        return self.result != Result.REFUSED

    @property
    def on_release(self) -> bool:
        """Tell whether the project's default branch now pins the release."""
        return self.result in (Result.MERGED, Result.UP_TO_DATE)
