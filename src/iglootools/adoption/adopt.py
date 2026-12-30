"""Move a project to a release of iglootools/common, through a pull request."""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path

from iglootools.adoption.events import (
    ConfigMoved,
    FastForwarded,
    FileAdded,
    FileChanged,
    Finishing,
    FinishingFailed,
    Locking,
    Report,
    fixed_files,
)
from iglootools.adoption.outcome import KeptWorktreeError, Outcome, OutcomeKind, Result
from iglootools.adoption.planning import Plan, newer_pin, plan, plan_setup_fixes
from iglootools.build.locks import FILES, Lock
from iglootools.build.owncommands import project_iglootools
from iglootools.git import local, worktree
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.kebab import kebab
from iglootools.parallel import CancelledError
from iglootools.process import Run, capture
from iglootools.projectsetup import fixing
from iglootools.projectsetup.model import SetupFinding, SetupRule
from iglootools.pullrequests import landing, pulls
from iglootools.pullrequests.events import Branched, Opened, Pushed
from iglootools.versions import CommitSha, Version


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
                f"`iglootools repo {family}` failed while adopting: run it on this"
                " branch, and commit what it changes."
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
        " fix. Fix each one, or document an exception; `iglootools repo lint-setup`"
        f" says what each asks for.\n\n{findings}"
    )


def branch_name(version: Version) -> str:
    """Return the name of the branch that adopts *version*."""
    return f"chore/iglootools-{version}"


def commit_message(
    version: Version,
    *,
    added: bool = False,
    fixed: Sequence[SetupRule] = (),
) -> str:
    """
    Return the message of the commit that moves the pins to *version*.

    It also says so when the commit *added* what the release generates, and names the
    setup rules it *fixed*.
    """
    return (
        f"chore: move to iglootools {version}\n\n"
        "Every pin on iglootools/common moves to the release: the reusable workflows,\n"
        "the Renovate presets and the iglootools command."
        + (
            "\n\nWhat the release generates in the project is written as it generates\n"
            "it: the workflows that call the shared ones, and the mise tasks for its\n"
            "checks among them."
            if added
            else ""
        )
        + (
            "\n\nSettings the release's setup rules have one right value for are\n"
            "corrected, as `iglootools repo lint-setup --fix` does:\n"
            + "\n".join(f"- {kebab(rule)}" for rule in fixed)
            if fixed
            else ""
        )
    )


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

TAIL_LINES = 5
"""How much of a failed task's output is reported."""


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
    change = _Change(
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
        pushed = _push_change_keeping(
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


@dataclass(frozen=True)
class _Change:
    """The release to move to, the branch that carries it, and how pushes take turns."""

    version: Version
    sha: CommitSha
    branch: str
    report: Report
    push_guard: AbstractContextManager[object]
    run_command: Run


@dataclass(frozen=True)
class _PushedChange:
    """The change is on GitHub; *failed* are the families that failed on the way."""

    failed: tuple[str, ...]


def _push_change_keeping(
    work: Path,
    change: _Change,
    *,
    keep: bool,
    run: Run,
) -> Outcome | _PushedChange:
    """Push the change from *work*; when *keep*, a failure says the worktree stays."""
    try:
        return _push_change(work, change, run=run)
    except (GitHubError, local.GitStepError, CancelledError) as error:
        if keep:
            raise KeptWorktreeError(work, error) from error
        raise


def _push_change(work: Path, change: _Change, *, run: Run) -> Outcome | _PushedChange:
    """
    In the checkout or worktree at *work*, on its default branch, push the change.

    Return how the adopt ends when there is nothing to push.
    """
    newer = newer_pin(work, change.version, run=run)
    if newer is not None:
        return Outcome(Result.REFUSED, OutcomeKind.NEWER_PIN, version=newer)
    start = worktree.read_start(work, change.branch, run=run)
    if (
        start == worktree.Start.NEW
        and not plan(work, change.version, change.sha, run=run).changed
    ):
        return Outcome(
            Result.UP_TO_DATE,
            OutcomeKind.ALREADY_ON_RELEASE,
            version=change.version,
        )
    worktree.switch_to(work, change.branch, start, run=run)
    change.report(Branched(change.branch))
    found = plan(work, change.version, change.sha, run=run)
    written = _move_pins(work, found, change.report, run=run)
    failed = _write_anew(work, found.finishing, change)
    # Only what git tracks already, or adopting wrote: a file a task left behind, in a
    # project that does not ignore it, must not reach a pull request that merges alone.
    changed = local.git(work, "diff", "--name-only", "-z", run=run).split("\0")
    paths = sorted({*written, *filter(None, changed)})
    with change.push_guard:
        local.commit_and_push(
            work,
            paths,
            commit_message(
                change.version,
                added=bool(found.additions),
                fixed=sorted({finding.rule for finding in found.fixes.fixed}),
            ),
            change.branch,
            run=run,
        )
    change.report(Pushed(change.branch))
    return _PushedChange(failed)


def _write_anew(
    root: Path,
    families: Sequence[str],
    change: _Change,
) -> tuple[str, ...]:
    """
    Run each of *families* of the project's checks at *root*; return those that failed.

    A failure does not stop the adopt: the pull request's checks report what the family
    would have written, and its description says to run it.
    """
    failed: list[str] = []
    for family in families:
        change.report(Finishing(family))
        command = [*_trusting(root), *project_iglootools("repo", family)]
        result = change.run_command(command, root)
        if result.returncode != 0:
            said = (result.stderr.strip() or result.stdout.strip()).splitlines()
            change.report(FinishingFailed(family, "\n".join(said[-TAIL_LINES:])))
            failed.append(family)
    return tuple(failed)


def _trusting(root: Path) -> list[str]:
    """
    Return what starts a command that has mise trust the configuration at *root*.

    A worktree sits in a temporary directory mise has never been told to trust, and
    mise refuses an untrusted mise.toml; this trusts it for the one command.
    """
    return ["env", f"MISE_TRUSTED_CONFIG_PATHS={root}"]


def _move_pins(root: Path, found: Plan, report: Report, *, run: Run) -> list[str]:
    """
    Write the moved pins and what the release adds, then regenerate the locks.

    Returns the paths to commit.
    """
    for path, rewritten in found.files.items():
        path.write_text(rewritten.text, encoding="utf-8")
        report(
            FileChanged(path.relative_to(root), rewritten.changed, rewritten.renamed),
        )
    fixing.write_fixes(root, found.fixes)
    for event in fixed_files(found.fixes):
        report(event)
    for old, new in found.configs.items():
        (root / old).rename(root / new)
        report(ConfigMoved(old, new))
    for path, addition in found.additions.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(addition.text, encoding="utf-8")
        report(FileAdded(path.relative_to(root), addition.kind))
    moved = sorted(
        {
            *(str(path.relative_to(root)) for path in [*found.files, *found.additions]),
            *map(str, found.fixes.changed),
            *map(str, [*found.configs.keys(), *found.configs.values()]),
        },
    )
    for lock in found.locks:
        report(Locking(lock))
        _regenerate(root, lock, run=run)
    return [
        *moved,
        *(
            name
            for lock in found.locks
            for name in FILES[lock].written
            if (root / name).exists()
        ),
    ]


def _regenerate(root: Path, lock: Lock, *, run: Run) -> None:
    """Regenerate *lock* at *root*; raises GitStepError when its tool fails."""
    command = [
        *_trusting(root),
        # `mise lock` honours it, and would lock that Python, not the pinned one.
        *(["env", "-u", "MISE_PYTHON_VERSION"] if lock == Lock.MISE else []),
        "mise",
        *(
            ["lock"]
            if lock == Lock.MISE
            else ["exec", "--", "uv", "lock", "--upgrade-package", "iglootools"]
        ),
    ]
    result = run(command, root)
    if result.returncode != 0:
        raise local.GitStepError(
            local.GitStepFailureKind.COMMAND_FAILED,
            command,
            result.stderr.strip(),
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
