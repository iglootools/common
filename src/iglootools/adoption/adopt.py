"""Move a project to a release of iglootools/common, through a pull request."""

import tomllib
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path

from iglootools import pins
from iglootools.adoption import callers, renames, toolrenames
from iglootools.build.locks import FILES, Lock
from iglootools.git import local, worktree
from iglootools.github import merge, prune, pulls
from iglootools.github.client import GitHub, GitHubError, Repository
from iglootools.github.events import Branched, Opened, Pushed
from iglootools.github.merge import Outcome as MergeOutcome
from iglootools.kebab import kebab
from iglootools.parallel import CancelledError
from iglootools.process import Run, capture
from iglootools.projectsetup import fixing
from iglootools.projectsetup.rules import MISE_TOML, SetupFinding, SetupRule
from iglootools.projectsetup.source import read_source


@dataclass(frozen=True)
class Plan:
    """
    What would move a project to a release of common.

    *files* holds the pin rewrites, *fixes* what the release's setup rules correct, and
    *additions* what else it writes: the workflows it generates, with the listing rows
    of new ones, and the rest callers.py describes. Each is made on the text the one
    before leaves. *configs* are the renamed tools' configuration files, old path to
    new, relative to the root, *locks* the lock files to regenerate afterwards, and
    *tasks* the project's mise tasks to run last.
    """

    version: str
    sha: str
    files: dict[Path, pins.Rewrite]
    fixes: fixing.SetupFixPlan = field(default_factory=fixing.SetupFixPlan)
    configs: Mapping[Path, Path] = field(default_factory=dict[Path, Path])
    additions: dict[Path, callers.Addition] = field(
        default_factory=dict[Path, callers.Addition],
    )
    locks: tuple[Lock, ...] = ()
    tasks: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        """Tell whether any file would change."""
        return bool(
            self.files or self.fixes.changed or self.configs or self.additions,
        )


def plan(root: Path, version: str, sha: str, *, run: Run = capture) -> Plan:
    """
    Plan the files under *root*, as they stand, that change to adopt *version*.

    Each pin on common moves to the release, and each command a release renamed is
    renamed with it, so the project's own tasks call what the release provides. What
    `lint-setup --fix` would correct is corrected, and the workflows common generates
    are written as the release generates them.
    """
    paths = sorted(
        {
            *pins.candidate_files(root, run=run),
            *renames.candidate_files(root, run=run),
            *toolrenames.candidate_files(root, run=run),
        },
    )
    files = {
        path: rewritten
        for path in paths
        for rewritten in [_rewrite(root, path, version, sha)]
        if rewritten.text != path.read_text(encoding="utf-8")
    }
    texts = {path: rewritten.text for path, rewritten in files.items()}
    fixes = plan_setup_fixes(root, texts, run=run)
    texts = {**texts, **{root / path: text for path, text in fixes.files.items()}}
    additions = {
        **callers.generated_workflows(root, version, sha, texts, run=run),
        **callers.mise_tasks(root, texts, run=run),
    }
    mise = root / "mise.toml"
    tasks = additions.get(mise)
    reference = (
        callers.task_reference(
            root,
            mise.read_text(encoding="utf-8"),
            tasks.text,
            texts,
        )
        if tasks is not None and tasks.kind == callers.AdditionKind.MISE_TASKS
        else {}
    )
    written = {**texts, **{path: addition.text for path, addition in additions.items()}}
    return Plan(
        version,
        sha,
        files,
        fixes=fixes,
        configs=toolrenames.moved_configs(root),
        additions={**additions, **reference},
        locks=(
            *(
                (Lock.MISE,)
                if mise in written and toolrenames.needs_locking(root, written[mise])
                else ()
            ),
            *((Lock.UV,) if (root / "uv.lock").is_file() else ()),
        ),
        tasks=_finishing_tasks(root, written),
    )


def _finishing_tasks(root: Path, texts: Mapping[Path, str]) -> tuple[str, ...]:
    """Return which of FINISHING_TASKS the project defines, once *texts* are written."""
    mise = root / MISE_TOML
    if not mise.is_file():
        return ()
    try:
        text = texts.get(mise) or mise.read_text(encoding="utf-8")
        defined = tomllib.loads(text).get("tasks", {})
    except tomllib.TOMLDecodeError:
        return ()
    return tuple(task for task in FINISHING_TASKS if task in defined)


def pull_body(
    version: str,
    left: Sequence[SetupFinding],
    failed: Sequence[str] = (),
) -> str:
    """
    Return the pull request's description: the move to *version*, and what is *left*.

    *left* are the setup findings adopting could not correct, and *failed* the mise
    tasks that failed, which whoever finishes the pull request starts from.
    """
    moved = "\n\n".join(
        [
            f"Moves every pin on iglootools/common to {version}.",
            *(
                f"`mise run {task}` failed while adopting: run it on this branch, and"
                " commit what it changes."
                for task in failed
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


def plan_setup_fixes(
    root: Path,
    texts: Mapping[Path, str],
    *,
    run: Run = capture,
) -> fixing.SetupFixPlan:
    """
    Plan what `lint-setup --fix` would correct at *root*, once *texts* are written.

    *texts* holds the files adopting already rewrites, by absolute path. Nothing in a
    repository without a mise.toml, which is no project to the setup rules, nor in one
    whose TOML is malformed, which its own checks report.
    """
    if not (root / MISE_TOML).is_file():
        return fixing.SetupFixPlan()
    relative = {path.relative_to(root): text for path, text in texts.items()}
    try:
        return fixing.plan_fixes(read_source(root, relative, run=run))
    except tomllib.TOMLDecodeError:
        return fixing.SetupFixPlan()


def _rewrite(root: Path, path: Path, version: str, sha: str) -> pins.Rewrite:
    """Return *path*'s text with its pins moved, and its old names renamed."""
    moved = pins.rewrite(path.read_text(encoding="utf-8"), version, sha)
    renamed, commands = renames.rename(moved.text)
    if path == root / toolrenames.MISE_TOML:
        renamed, names = toolrenames.rename(renamed)
        return pins.Rewrite(renamed, moved.changed, commands + names)
    raised, count = toolrenames.raise_mise(renamed)
    return pins.Rewrite(raised, moved.changed + count, commands)


def newer_pin(root: Path, version: str, *, run: Run = capture) -> str | None:
    """Return the newest release *root* already pins, when newer than *version*."""
    found, _ = pins.scan(root, run=run)
    pinned = [r.version for r in found if r.version is not None]
    newest = max(pinned, key=_version_key, default=None)
    if newest is not None and _version_key(newest) > _version_key(version):
        return newest
    return None


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def branch_name(version: str) -> str:
    """Return the name of the branch that adopts *version*."""
    return f"chore/iglootools-{version}"


class Start(StrEnum):
    """Where an adopt with no pull request yet picks up."""

    NEW = "new"
    LOCAL = "local"
    REMOTE = "remote"


def where_to_start(*, local_branch: bool, remote_branch: bool) -> Start:
    """Continue from the branch an earlier run left, the remote copy first."""
    if remote_branch:
        return Start.REMOTE
    if local_branch:
        return Start.LOCAL
    return Start.NEW


def commit_message(
    version: str,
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

FINISHING_TASKS = ("gen", "fmt")
"""The mise tasks adopting ends with, for what the release generates or formats anew."""
TASK_TAIL_LINES = 5
"""How much of a failed task's output is reported."""


@dataclass(frozen=True)
class FileChanged:
    """A progress event: adopt moved *pins* pins and *renamed* old names in *path*."""

    path: Path
    pins: int
    renamed: int


@dataclass(frozen=True)
class FileAdded:
    """A progress event: adopt added what *kind* names in *path*."""

    path: Path
    kind: callers.AdditionKind


@dataclass(frozen=True)
class ConfigMoved:
    """A progress event: adopt moved a renamed tool's configuration to *path*."""

    old: Path
    path: Path


@dataclass(frozen=True)
class FileFixed:
    """A progress event: adopt corrected what *rules* report in *path*."""

    path: Path
    rules: tuple[SetupRule, ...]


@dataclass(frozen=True)
class Locking:
    """A progress event: adopt is regenerating *lock*."""

    lock: Lock


@dataclass(frozen=True)
class RunningTask:
    """A progress event: adopt is running the project's mise *task*."""

    task: str


@dataclass(frozen=True)
class TaskFailed:
    """A progress event: the project's mise *task* failed, its last lines *said*."""

    task: str
    said: str


@dataclass(frozen=True)
class FastForwarded:
    """A progress event: after the merge, *base* was fast-forwarded, or left alone."""

    base: str
    result: worktree.FastForward | local.GitStepError


type AdoptEvent = (
    Branched
    | Pushed
    | Opened
    | FileChanged
    | FileAdded
    | FileFixed
    | ConfigMoved
    | Locking
    | RunningTask
    | TaskFailed
    | FastForwarded
    | merge.Waiting
)
"""A step of an adopt, as it happens."""

type Report = Callable[[AdoptEvent], None]
"""Receives each event of an adopt as it happens."""


class Result(StrEnum):
    """How an adopt ended."""

    MERGED = "merged"
    UP_TO_DATE = "up-to-date"
    OPENED = "opened"
    REFUSED = "refused"


class OutcomeKind(StrEnum):
    """Why an adopt ended as it did."""

    ALREADY_MERGED = "already-merged"
    CLOSED_UNMERGED = "closed-unmerged"
    NEWER_PIN = "newer-pin"
    ALREADY_ON_RELEASE = "already-on-release"
    NOT_MERGED = "not-merged"
    MERGE_ENDED = "merge-ended"
    INTERRUPTED = "interrupted"
    FAILED = "failed"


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
    version: str = ""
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


class PreviewKind(StrEnum):
    """Where an adopt would start from, which decides what it would do."""

    ALREADY_MERGED = "already-merged"
    CLOSED_UNMERGED = "closed-unmerged"
    RESUME = "resume"
    NEWER_PIN = "newer-pin"
    ALREADY_ON_RELEASE = "already-on-release"
    CHANGE = "change"


@dataclass(frozen=True)
class Preview:
    """
    What an adopt would do, from the state a run starts from.

    The fields *kind* uses: *pull_number*, the pull request already there
    (ALREADY_MERGED, CLOSED_UNMERGED, RESUME); *newer*, the release already pinned
    (NEWER_PIN); and for CHANGE, *start*, where the branch would come from, *moves*, the
    files it would change or add, as the events a run would report, *locks*, the lock
    files it would regenerate, and *tasks*, the mise tasks it would run. *merge_it*,
    *update_plugin* and *workplace* are what the run was asked to do once the pull
    request is open.
    """

    kind: PreviewKind
    version: str
    branch: str
    merge_it: bool
    update_plugin: bool
    workplace: Workplace
    pull_number: int | None = None
    newer: str = ""
    start: Start = Start.NEW
    moves: tuple[FileChanged | FileFixed | ConfigMoved | FileAdded, ...] = ()
    locks: tuple[Lock, ...] = ()
    tasks: tuple[str, ...] = ()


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
    state, number = prune.latest_pull(github, repository, branch)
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
        case prune.PullState.MERGED:
            return replace(decided, kind=PreviewKind.ALREADY_MERGED)
        case prune.PullState.CLOSED:
            return replace(decided, kind=PreviewKind.CLOSED_UNMERGED)
        case prune.PullState.OPEN:
            return replace(decided, kind=PreviewKind.RESUME)
        case prune.PullState.NONE:
            pass  # no pull request yet: plan one below
    newer = newer_pin(root, found.version, run=run)
    if newer is not None:
        return replace(decided, kind=PreviewKind.NEWER_PIN, newer=newer)
    start = where_to_start(
        local_branch=local.has_local_branch(root, branch, run=run),
        remote_branch=local.has_remote_branch(root, branch, run=run),
    )
    if start == Start.NEW and not found.changed:
        return replace(decided, kind=PreviewKind.ALREADY_ON_RELEASE)
    moves = (
        *(
            FileChanged(path.relative_to(root), rewritten.changed, rewritten.renamed)
            for path, rewritten in found.files.items()
        ),
        *_fixed_files(found.fixes),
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
        tasks=found.tasks,
    )


def adopt(
    root: Path,
    github: GitHub,
    repository: Repository,
    version: str,
    sha: str,
    *,
    merge_it: bool,
    report: Report,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    run: Run = capture,
    run_task: Run = capture,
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
    serialises pushes when several projects run at once. *run_task* runs the project's
    own mise tasks, in an environment free of this process's. Raises GitStepError when a
    git or uv step fails, GitHubError when GitHub does; with *keep_worktree*, a failure
    in the worktree is raised as a KeptWorktreeError saying where it was kept.
    """
    branch = branch_name(version)
    state, number = prune.latest_pull(github, repository, branch)
    base = pulls.default_branch(github, repository)
    match state:
        case prune.PullState.MERGED:
            return Outcome(Result.UP_TO_DATE, OutcomeKind.ALREADY_MERGED, number)
        case prune.PullState.CLOSED:
            return Outcome(
                Result.REFUSED,
                OutcomeKind.CLOSED_UNMERGED,
                number,
                branch=branch,
            )
        case prune.PullState.OPEN if number is not None:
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
        case prune.PullState.OPEN | prune.PullState.NONE:
            pass  # nothing to resume: open one below
    change = _Change(
        version,
        sha,
        branch,
        report,
        push_guard or nullcontext(),
        run_task,
    )
    local.git(root, "fetch", "-q", "origin", base, run=run)
    with worktree.temporary_worktree(
        root,
        f"origin/{base}",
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
    number = pulls.open_pull(
        github,
        repository,
        head=branch,
        base=base,
        title=f"chore: move to iglootools {version}",
        body=pull_body(version, left, pushed.failed),
    )
    report(Opened(repository, number))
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

    version: str
    sha: str
    branch: str
    report: Report
    push_guard: AbstractContextManager[object]
    run_task: Run


@dataclass(frozen=True)
class _PushedChange:
    """The change is on GitHub; *failed* are the mise tasks that failed on the way."""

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
    start = where_to_start(
        local_branch=local.has_local_branch(work, change.branch, run=run),
        remote_branch=local.has_remote_branch(work, change.branch, run=run),
    )
    if (
        start == Start.NEW
        and not plan(work, change.version, change.sha, run=run).changed
    ):
        return Outcome(
            Result.UP_TO_DATE,
            OutcomeKind.ALREADY_ON_RELEASE,
            version=change.version,
        )
    _switch(work, change.branch, start, run=run)
    change.report(Branched(change.branch))
    found = plan(work, change.version, change.sha, run=run)
    written = _move_pins(work, found, change.report, run=run)
    failed = _run_tasks(work, found.tasks, change)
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


def _run_tasks(root: Path, tasks: Sequence[str], change: _Change) -> tuple[str, ...]:
    """
    Run each of the project's mise *tasks* at *root*, and return those that failed.

    A failure does not stop the adopt: the pull request's checks report what the task
    would have written, and its description says to run it.
    """
    failed: list[str] = []
    for task in tasks:
        change.report(RunningTask(task))
        command = [*_trusting(root), "mise", "run", task]
        result = change.run_task(command, root)
        if result.returncode != 0:
            said = (result.stderr.strip() or result.stdout.strip()).splitlines()
            change.report(TaskFailed(task, "\n".join(said[-TASK_TAIL_LINES:])))
            failed.append(task)
    return tuple(failed)


def _trusting(root: Path) -> list[str]:
    """
    Return what starts a command that has mise trust the configuration at *root*.

    A worktree sits in a temporary directory mise has never been told to trust, and
    mise refuses an untrusted mise.toml; this trusts it for the one command.
    """
    return ["env", f"MISE_TRUSTED_CONFIG_PATHS={root}"]


def _switch(root: Path, branch: str, start: Start, *, run: Run) -> None:
    match start:
        case Start.NEW:
            local.git(root, "switch", "-q", "-c", branch, run=run)
        case Start.LOCAL:
            local.git(root, "switch", "-q", branch, run=run)
        case Start.REMOTE:
            local.git(root, "fetch", "-q", "origin", branch, run=run)
            local.git(root, "switch", "-q", "-C", branch, f"origin/{branch}", run=run)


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
    for event in _fixed_files(found.fixes):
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


def _fixed_files(fixes: fixing.SetupFixPlan) -> list[FileFixed]:
    """Return an event per file *fixes* changes, with the rules it is changed for."""
    return [
        FileFixed(
            path,
            tuple(sorted({f.rule for f in fixes.fixed if f.path == path})),
        )
        for path in fixes.changed
    ]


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
    outcome = merge.merge_when_green(
        github,
        repository,
        number,
        sleep=sleep,
        now=now,
        report=report,
    )
    if not outcome.merged:
        return Outcome(Result.REFUSED, OutcomeKind.MERGE_ENDED, number, merge=outcome)
    tidied = tidy_after_merge(
        root,
        branch,
        base,
        workplace,
        branch_deleted=outcome.branch_deleted,
        run=run,
    )
    if tidied is None:
        return Outcome(Result.MERGED, OutcomeKind.MERGE_ENDED, number, merge=outcome)
    report(FastForwarded(base, tidied))
    return Outcome(
        Result.MERGED,
        OutcomeKind.MERGE_ENDED,
        number,
        merge=outcome,
        base=base,
        fast_forward=tidied,
    )


def tidy_after_merge(
    root: Path,
    branch: str,
    base: str,
    workplace: Workplace,
    *,
    branch_deleted: bool,
    run: Run = capture,
) -> worktree.FastForward | local.GitStepError | None:
    """
    Tidy the checkout at *root* once the pull request merged; return what became of it.

    Deletes the local *branch* when GitHub's copy was deleted, unless a checkout someone
    switched to *branch* keeps it, since cleaning up would switch that checkout; *base*
    is fast-forwarded where safe unless *skip_fast_forward*. Returns what that did,
    as fast_forward_where_safe does, or None when it was not tried.
    """
    kept_by = local.checkout_of(root, branch, run=run)
    if branch_deleted and kept_by is None:
        local.clean_local(root, branch, base, run=run)
    if workplace.skip_fast_forward:
        return None
    return worktree.fast_forward_where_safe(root, base, run=run)
