"""Move a project to a release of iglootools/common, through a pull request."""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path

from iglootools.adoption.change import Change, push_change_keeping
from iglootools.adoption.events import (
    FastForwarded,
    Report,
)
from iglootools.adoption.outcome import Outcome, OutcomeKind, Result
from iglootools.adoption.planning import plan_setup_fixes
from iglootools.foundation.kebab import kebab
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import CommitSha, Version
from iglootools.pullrequests import landing, pulls
from iglootools.pullrequests.events import Opened
from iglootools.services.github.client import GitHub, Repository
from iglootools.standards.setup.findings import SetupFinding
from iglootools.tools.git import worktree


def pull_body(
    version: Version,
    left: Sequence[SetupFinding],
    failed: Sequence[str] = (),
) -> str:
    """
    Return the pull request's description: the move to *version*, and what is *left*.

    *left* are the setup findings adopting could not correct, and *failed* the
    families that failed to write, which whoever finishes the pull request starts from.
    """
    moved = "\n\n".join(
        [
            f"Moves every pin on iglootools/common to {version}.",
            *(
                f"`iglootools repo checks {family}` failed while adopting: run it on"
                " this branch, and commit what it changes."
                for family in failed
            ),
        ],
    )
    if not left:
        return moved
    findings = "\n".join(
        f"- [ ] `{kebab(found.rule)}` in `{found.path}:{found.line}`: {found.subject}"
        for found in left
    )
    return (
        f"{moved}\n\n"
        "The release's setup rules also report what follows, which has no single right"
        " fix. Fix each one, or document an exception; `iglootools repo setup lint`"
        f" says what each asks for.\n\n{findings}"
    )


def branch_name(version: Version) -> str:
    """Return the name of the branch that adopts *version*."""
    return f"chore/iglootools-{version}"


@dataclass(frozen=True)
class Workplace:
    """
    What adopt leaves behind it, in its worktree and the project's checkout.

    Adopt always works in a temporary worktree, so the checkout is never switched and
    another session can go on working there, then fast-forwards the checkout's default
    branch once the pull request merges, where that is safe. To finish the branch by
    hand, adopt with merge_it off and check the branch out in any worktree.
    *keep_worktree* keeps the worktree when a step in it fails, to inspect;
    *skip_fast_forward* leaves the default branch where it is.
    """

    keep_worktree: bool = False
    skip_fast_forward: bool = False


IN_WORKTREE = Workplace()


def adopt(
    root: Path,
    github: GitHub,
    repository: Repository,
    version: Version,
    sha: CommitSha,
    *,
    merge_it: bool,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run = capture,
    run_command: Run = capture,
    push_guard: AbstractContextManager[object] | None = None,
    workplace: Workplace = IN_WORKTREE,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> Outcome:
    """
    Move *root* to *version* through a pull request, merged once green.

    Works where *workplace* says: by default in a temporary worktree made by
    *make_dir_fn*, leaving the checkout at *root* as it is. Safe to run again, after an
    interruption or alongside other projects: it picks up from the pull request or
    branch an earlier run left, commits only what still differs, and does nothing once
    the release is merged or already in place. A pull request for the release that was
    closed without merging is refused, since someone closed it on purpose. *push_guard*
    serialises pushes when several projects run at once. *run_command* runs the
    project's own iglootools, in an environment free of this process's. Raises
    GitStepError when a git or uv step fails, GitHubError when GitHub does; with
    *keep_worktree*, a failure in the worktree is raised as a KeptWorktreeError saying
    where it was kept.
    """
    branch = branch_name(version)
    state, number = pulls.latest_pull(github, repository, branch)
    base = pulls.default_branch(github, repository)
    match state:
        case pulls.PullState.MERGED:
            return Outcome(Result.UP_TO_DATE, OutcomeKind.ALREADY_MERGED, number)
        case pulls.PullState.CLOSED:
            return Outcome(
                Result.REFUSED,
                OutcomeKind.CLOSED_UNMERGED,
                number,
                branch=branch,
            )
        case pulls.PullState.OPEN if number is not None:
            report(Opened(repository, number, resumed=True))
            return _finish(
                root,
                github,
                repository,
                number,
                branch,
                base=base,
                merge_it=merge_it,
                workplace=workplace,
                report=report,
                sleep=sleep,
                now=now,
                run=run,
            )
        case pulls.PullState.OPEN | pulls.PullState.NONE:
            pass  # nothing to resume: open one below
    change = Change(
        version,
        sha,
        branch,
        report,
        push_guard or nullcontext(),
        run_command,
    )
    with worktree.worktree_at_base(
        root,
        base,
        name=f"adopt-{repository.name}",
        keep_on_failure=workplace.keep_worktree,
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        pushed = push_change_keeping(
            work,
            change,
            keep=workplace.keep_worktree,
            run=run,
        )
        left = plan_setup_fixes(work, {}, run=run).left
    if isinstance(pushed, Outcome):
        return pushed
    number = landing.propose(
        github,
        repository,
        head=branch,
        base=base,
        title=f"chore: move to iglootools {version}",
        body=pull_body(version, left, pushed.failed),
        report=report,
    )
    return _finish(
        root,
        github,
        repository,
        number,
        branch,
        base=base,
        merge_it=merge_it,
        workplace=workplace,
        report=report,
        sleep=sleep,
        now=now,
        run=run,
    )


def _finish(
    root: Path,
    github: GitHub,
    repository: Repository,
    number: int,
    branch: str,
    *,
    base: str,
    merge_it: bool,
    workplace: Workplace,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run,
) -> Outcome:
    if not merge_it:
        return Outcome(Result.OPENED, OutcomeKind.NOT_MERGED, number)
    landed = landing.land(
        root,
        github,
        repository,
        number,
        branch=branch,
        base=base,
        skip_fast_forward=workplace.skip_fast_forward,
        report=report,
        sleep=sleep,
        now=now,
        run=run,
    )
    if not landed.merge.merged:
        return Outcome(
            Result.REFUSED,
            OutcomeKind.MERGE_ENDED,
            number,
            merge=landed.merge,
        )
    merged = Outcome(
        Result.MERGED,
        OutcomeKind.MERGE_ENDED,
        number,
        merge=landed.merge,
    )
    if landed.fast_forward is None:
        return merged
    report(FastForwarded(base, landed.fast_forward))
    return replace(merged, base=base, fast_forward=landed.fast_forward)
