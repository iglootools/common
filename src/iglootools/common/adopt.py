"""Move a project to a release of iglootools/common, through a pull request."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from iglootools.common import callers, pins, renames
from iglootools.github import local, merge, prune, pulls, worktree
from iglootools.github.client import GitHub, GitHubError, Repository, Run, capture
from iglootools.github.events import Branched, Opened, Pushed
from iglootools.workspace.parallel import CancelledError


@dataclass(frozen=True)
class Plan:
    """
    What would move a project to a release of common.

    *files* holds the pin rewrites, and *additions* the shared workflows' callers the
    project lacks, with their listing rows (callers.py).
    """

    version: str
    sha: str
    files: dict[Path, pins.Rewrite]
    additions: dict[Path, callers.Addition] = field(
        default_factory=dict[Path, callers.Addition],
    )

    @property
    def changed(self) -> bool:
        """Tell whether any file would change."""
        return bool(self.files) or bool(self.additions)


def plan(root: Path, version: str, sha: str, *, run: Run = capture) -> Plan:
    """
    Plan the files under *root*, as they stand, that change to adopt *version*.

    Each pin on common moves to the release, and each command a release renamed is
    renamed with it, so the project's own tasks call what the release provides. A
    shared workflow's caller the project lacks is added, pinned to the release, and so
    are the plugins a project with Python code enables, in `.claude/settings.json`; a
    dev container is made to install the recommended VSCode extensions.
    """
    paths = sorted(
        {*pins.candidate_files(root, run=run), *renames.candidate_files(root, run=run)},
    )
    files = {
        path: rewritten
        for path in paths
        for rewritten in [_rewrite(path.read_text(encoding="utf-8"), version, sha)]
        if rewritten.text != path.read_text(encoding="utf-8")
    }
    texts = {path: rewritten.text for path, rewritten in files.items()}
    additions = {
        **callers.missing_callers(root, version, sha, texts),
        **callers.missing_plugins(root, texts, run=run),
        **callers.devcontainer_extensions(root, texts),
        **callers.mise_tasks(root, texts, run=run),
    }
    return Plan(version, sha, files, additions)


def _rewrite(text: str, version: str, sha: str) -> pins.Rewrite:
    moved = pins.rewrite(text, version, sha)
    renamed, count = renames.rename(moved.text)
    return pins.Rewrite(renamed, moved.changed, count)


def newer_pin(root: Path, version: str, *, run: Run = capture) -> str | None:
    """Return the newest release *root* already pins, when newer than *version*."""
    found, _ = pins.scan(root, run=run)
    pinned = [r.version for r in found if r.version]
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


def commit_message(version: str, *, added: bool = False) -> str:
    """
    Return the message of the commit that moves the pins to *version*.

    It also says so when the commit *added* a shared workflow's caller.
    """
    return (
        f"chore: move to iglootools {version}\n\n"
        "Every pin on iglootools/common moves to the release: the reusable workflows,\n"
        "the Renovate presets and the iglootools command."
        + (
            "\n\nThe project lacked a caller of a shared workflow its files call for,\n"
            "so the release's copy is added, pinned to it, and listed with the others."
            if added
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


@dataclass(frozen=True)
class FileChanged:
    """A progress event: adopt moved *pins* pins and *renamed* commands in *path*."""

    path: Path
    pins: int
    renamed: int


@dataclass(frozen=True)
class FileAdded:
    """A progress event: adopt added *what* in *path*."""

    path: Path
    what: str


@dataclass(frozen=True)
class Locking:
    """A progress event: adopt is regenerating uv.lock."""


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
    | Locking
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


type AdoptFailure = GitHubError | local.GitStepError | CancelledError
"""An error that ended one project's adopt, kept with its kind, fields and notes."""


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
    merge: merge.Outcome | None = None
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


PLUGIN_STEP = "Would update the Claude Code plugin installed for the project."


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
) -> list[str]:
    """
    List what adopt would do, from the state a run starts from, one step per line.

    *update_plugin* adds the plugin update to every path that ends on the release.
    """
    branch = branch_name(found.version)
    state, number = prune.latest_pull(github, repository, branch)
    plugin = [PLUGIN_STEP] if update_plugin else []
    fast_forward = (
        []
        if workplace.skip_fast_forward
        else ["Would fast-forward the checkout's default branch, where that is safe."]
    )
    finish = (
        [
            "Would merge it once every check has passed, then delete the branch.",
            *fast_forward,
            *plugin,
        ]
        if merge_it
        else ["Would stop there (--no-merge)."]
    )
    match state:
        case prune.PullState.MERGED:
            return [f"Already merged in #{number}: nothing to do.", *plugin]
        case prune.PullState.CLOSED:
            return [f"Would refuse: #{number} was closed without merging."]
        case prune.PullState.OPEN:
            return [f"Would resume #{number}.", *finish]
        case prune.PullState.NONE:
            pass  # no pull request yet: plan one below
    newer = newer_pin(root, found.version, run=run)
    if newer:
        return [f"Would refuse: the project already pins the newer {newer}."]
    start = where_to_start(
        local_branch=local.has_local_branch(root, branch, run=run),
        remote_branch=local.has_remote_branch(root, branch, run=run),
    )
    if start == Start.NEW and not found.changed:
        return [f"Already on iglootools {found.version}: nothing to do.", *plugin]
    moves = [
        *(
            f"Would change {rewritten.describe()} in {path.relative_to(root)}"
            for path, rewritten in found.files.items()
        ),
        *(
            f"Would add {addition.what} in {path.relative_to(root)}"
            for path, addition in found.additions.items()
        ),
    ]
    opening = {
        Start.NEW: f"Would create {branch} from the default branch, up to date",
        Start.LOCAL: f"Would continue on the local {branch} an earlier run left",
        Start.REMOTE: (
            f"Would continue from {branch} on GitHub, which an earlier run pushed"
        ),
    }[start]
    removal = "Would remove the worktree" + (
        ", or keep it if a step fails." if workplace.keep_worktree else "."
    )
    return [
        opening + ", in a temporary worktree.",
        *moves,
        *(["Would regenerate uv.lock."] if (root / "uv.lock").is_file() else []),
        (
            "Would commit what still differs, and push: "
            f"chore: move to iglootools {found.version}."
        ),
        removal,
        "Would open a pull request into the default branch.",
        *finish,
    ]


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
    serialises pushes when several projects run at once. Raises GitStepError when a git
    or uv step fails, GitHubError when GitHub does; with *keep_worktree*, an error
    raised in the worktree carries a note saying where it was kept.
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
    change = _Change(version, sha, branch, report, push_guard or nullcontext())
    local.git(root, "fetch", "-q", "origin", base, run=run)
    with worktree.temporary_worktree(
        root,
        f"origin/{base}",
        name=f"adopt-{repository.name}",
        keep_on_failure=workplace.keep_worktree,
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        stopped = _push_change(work, change, run=run)
    if stopped is not None:
        return stopped
    number = pulls.open_pull(
        github,
        repository,
        head=branch,
        base=base,
        title=f"chore: move to iglootools {version}",
        body=f"Moves every pin on iglootools/common to {version}.",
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


def _push_change(work: Path, change: _Change, *, run: Run) -> Outcome | None:
    """
    In the checkout or worktree at *work*, on its default branch, push the change.

    Return how the adopt ends when there is nothing to push, None once pushed.
    """
    newer = newer_pin(work, change.version, run=run)
    if newer:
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
    paths = _move_pins(work, found, change.report, run=run)
    with change.push_guard:
        local.commit_and_push(
            work,
            paths,
            commit_message(change.version, added=bool(found.additions)),
            change.branch,
            run=run,
        )
    change.report(Pushed(change.branch))
    return None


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
    Write the moved pins and the added callers, then refresh uv.lock.

    Returns the paths to commit.
    """
    for path, rewritten in found.files.items():
        path.write_text(rewritten.text, encoding="utf-8")
        report(
            FileChanged(path.relative_to(root), rewritten.changed, rewritten.renamed),
        )
    for path, addition in found.additions.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(addition.text, encoding="utf-8")
        report(FileAdded(path.relative_to(root), addition.what))
    moved = sorted(
        {str(path.relative_to(root)) for path in [*found.files, *found.additions]},
    )
    if (root / "uv.lock").is_file():
        report(Locking())
        # A worktree sits in a temporary directory mise has never been told to trust,
        # and mise refuses an untrusted mise.toml; this trusts it for the one command.
        command = [
            "env",
            f"MISE_TRUSTED_CONFIG_PATHS={root}",
            "mise",
            "exec",
            "--",
            "uv",
            "lock",
            "--upgrade-package",
            "iglootools",
        ]
        result = run(command, root)
        if result.returncode != 0:
            raise local.GitStepError(
                local.GitStepFailureKind.COMMAND_FAILED,
                command,
                result.stderr.strip(),
            )
        return [*moved, "uv.lock"]
    else:
        return moved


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
