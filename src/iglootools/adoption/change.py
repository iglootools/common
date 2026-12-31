"""Make and push the change that moves a project to a release."""

from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from iglootools.adoption.events import (
    ConfigMoved,
    FileAdded,
    FileChanged,
    Finishing,
    FinishingFailed,
    Locking,
    Report,
    fixed_files,
)
from iglootools.adoption.outcome import KeptWorktreeError, Outcome, OutcomeKind, Result
from iglootools.adoption.planning import Plan, newer_pin, plan
from iglootools.foundation.kebab import kebab
from iglootools.foundation.parallel import CancelledError
from iglootools.foundation.process import Run
from iglootools.foundation.versions import CommitSha, Version
from iglootools.project.locks import FILES, Lock
from iglootools.project.owncommands import project_iglootools
from iglootools.pullrequests.events import Branched, Pushed
from iglootools.services.github.client import GitHubError
from iglootools.standards.setup import fixing
from iglootools.standards.setup.findings import SetupRule
from iglootools.tools.git import local, worktree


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
            "corrected, as `iglootools repo setup lint --fix` does:\n"
            + "\n".join(f"- {kebab(rule)}" for rule in fixed)
            if fixed
            else ""
        )
    )


TAIL_LINES = 5
"""How much of a failed task's output is reported."""


@dataclass(frozen=True)
class Change:
    """The release to move to, the branch that carries it, and how pushes take turns."""

    version: Version
    sha: CommitSha
    branch: str
    report: Report
    push_guard: AbstractContextManager[object]
    run_command: Run


@dataclass(frozen=True)
class PushedChange:
    """The change is on GitHub; *failed* are the families that failed on the way."""

    failed: tuple[str, ...]


def push_change_keeping(
    work: Path,
    change: Change,
    *,
    keep: bool,
    run: Run,
) -> Outcome | PushedChange:
    """Push the change from *work*; when *keep*, a failure says the worktree stays."""
    try:
        return _push_change(work, change, run=run)
    except (GitHubError, local.GitStepError, CancelledError) as error:
        if keep:
            raise KeptWorktreeError(work, error) from error
        raise


def _push_change(work: Path, change: Change, *, run: Run) -> Outcome | PushedChange:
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
    return PushedChange(failed)


def _write_anew(
    root: Path,
    families: Sequence[str],
    change: Change,
) -> tuple[str, ...]:
    """
    Run each of *families* of the project's checks at *root*; return those that failed.

    A failure does not stop the adopt: the pull request's checks report what the family
    would have written, and its description says to run it.
    """
    failed: list[str] = []
    for family in families:
        change.report(Finishing(family))
        command = [*_trusting(root), *project_iglootools("repo", "checks", family)]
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
