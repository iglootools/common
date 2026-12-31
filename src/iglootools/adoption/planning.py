"""Plan what moving a project to a release of iglootools/common changes in its files."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from iglootools.adoption import callers, renames, toolrenames
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import CommitSha, Version
from iglootools.pins import references
from iglootools.project import locks as project_locks
from iglootools.project.locks import Lock
from iglootools.standards.setup import fixing
from iglootools.standards.setup.model import MISE_TOML
from iglootools.standards.setup.source import read_source


@dataclass(frozen=True)
class Plan:
    """
    What would move a project to a release of common.

    *files* holds the pin rewrites, *fixes* what the release's setup rules correct, and
    *additions* what else it writes: the workflows it generates, with the listing rows
    of new ones, and the rest callers.py describes. Each is made on the text the one
    before leaves. *configs* are the renamed tools' configuration files, old path to
    new, relative to the root, *locks* the lock files to regenerate afterwards, and
    *finishing* the families whose checks run last, to write what the release changes.
    """

    version: Version
    sha: CommitSha
    files: dict[Path, references.Rewrite]
    fixes: fixing.SetupFixPlan = field(default_factory=fixing.SetupFixPlan)
    configs: Mapping[Path, Path] = field(default_factory=dict[Path, Path])
    additions: dict[Path, callers.Addition] = field(
        default_factory=dict[Path, callers.Addition],
    )
    locks: tuple[Lock, ...] = ()
    finishing: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        """Tell whether any file would change."""
        return bool(
            self.files or self.fixes.changed or self.configs or self.additions,
        )


def plan(
    root: Path,
    version: Version,
    sha: CommitSha,
    *,
    run: Run = capture,
    renamed: renames.Renames = renames.RENAMED,
) -> Plan:
    """
    Plan the files under *root*, as they stand, that change to adopt *version*.

    Each pin on common moves to the release, and each command a release renamed is
    renamed with it, so the project's own tasks call what the release provides. What
    `lint-setup --fix` would correct is corrected, and the workflows common generates
    are written as the release generates them.
    """
    paths = sorted(
        {
            *references.candidate_files(root, run=run),
            *renames.candidate_files(root, run=run),
            *toolrenames.candidate_files(root, run=run),
        },
    )
    files = {
        path: rewritten
        for path in paths
        for rewritten in [_rewrite(root, path, version, sha, renamed)]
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
        finishing=FINISHING if project_locks.locks_iglootools(root) else (),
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


def _rewrite(
    root: Path,
    path: Path,
    version: Version,
    sha: CommitSha,
    renamed: renames.Renames,
) -> references.Rewrite:
    """Return *path*'s text with its pins moved, and its old names renamed."""
    moved = references.rewrite(path.read_text(encoding="utf-8"), version, sha)
    text, commands = renames.rename(moved.text, renamed)
    if path == root / toolrenames.MISE_TOML:
        text, names = toolrenames.rename(text)
        return references.Rewrite(text, moved.changed, commands + names)
    raised, count = toolrenames.raise_mise(text)
    return references.Rewrite(raised, moved.changed + count, commands)


def newer_pin(root: Path, version: Version, *, run: Run = capture) -> Version | None:
    """Return the newest release *root* already pins, when newer than *version*."""
    found, _ = references.scan(root, run=run)
    pinned = [r.version for r in found if r.version is not None]
    newest = max(pinned, default=None)
    if newest is not None and newest > version:
        return newest
    return None


FINISHING = ("gen", "fmt")
"""
The families adopting ends with, for what the release generates or formats anew.

Both run in a project whose uv.lock has the iglootools command, on the release just
locked.
"""
