"""
Plan and carry out the fixes the setup rules' findings hold.

One fix can bring a finding of its own, as an extension recommended is one the dev
container must install, so the plan applies the fixes to the files in memory and
checks the project again, until nothing it can fix is left. A fix that cannot be made
safely changes nothing, and its finding stays.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import reduce
from pathlib import Path
from stat import S_IXGRP, S_IXOTH, S_IXUSR

from iglootools.project.taskblock import BEGIN_PREFIX
from iglootools.standards.setup import (
    extensionedit,
    jsonedit,
    tomledit,
    typechecker,
    yamledit,
)
from iglootools.standards.setup.check import check_project
from iglootools.standards.setup.findings import SetupFinding
from iglootools.standards.setup.fixes import (
    AddAfterHeader,
    AddItem,
    AddLine,
    AddUvUpdates,
    DisableVersionUpdates,
    EnablePlugins,
    MakeExecutable,
    MoveToTy,
    Recommend,
    RemoveItem,
    ReplaceItem,
    SetShebang,
    SetValue,
    SetYamlKey,
    SyncExtensions,
    TextFix,
)
from iglootools.standards.setup.model import VSCODE_EXTENSIONS
from iglootools.standards.setup.reading import ProjectSource, read_project
from iglootools.standards.setup.rules import editor
from iglootools.tools.claude import plugin

MAX_PASSES = 5
"""How often the project is checked again; two are enough for every rule so far."""


@dataclass(frozen=True)
class SetupFixPlan:
    """
    What fixing a project would change, and what it would leave.

    *files* holds each changed file's new text and *executables* the files to make
    executable, by their path relative to the root. *fixed* are the findings that go,
    and *left* those a person has to look at.
    """

    files: Mapping[Path, str] = field(default_factory=dict[Path, str])
    executables: frozenset[Path] = frozenset()
    fixed: tuple[SetupFinding, ...] = ()
    left: tuple[SetupFinding, ...] = ()

    @property
    def changed(self) -> tuple[Path, ...]:
        """Every file the plan changes, in order."""
        return tuple(sorted({*self.files, *self.executables}))


@dataclass(frozen=True)
class _Changes:
    """The files as changed so far."""

    files: Mapping[Path, str]
    executables: frozenset[Path] = frozenset()


def plan_fixes(source: ProjectSource) -> SetupFixPlan:
    """Plan the fixes of the project *source* describes; changes nothing."""
    changes = _Changes(source.texts)
    found: list[SetupFinding] = []
    left = check_project(read_project(source))
    for _ in range(MAX_PASSES):
        found.extend(left)
        changed = reduce(
            lambda made, finding: _apply(source.root, made, finding),
            left,
            changes,
        )
        if changed == changes:
            break
        changes = changed
        left = check_project(read_project(_with_changes(source, changes)))
    remaining = {_identity(finding) for finding in left}
    return SetupFixPlan(
        files={
            path: text
            for path, text in changes.files.items()
            if text != source.texts.get(path)
        },
        executables=changes.executables,
        fixed=tuple(
            {
                _identity(finding): finding
                for finding in found
                if _identity(finding) not in remaining
            }.values(),
        ),
        left=tuple(left),
    )


def write_fixes(root: Path, plan: SetupFixPlan) -> None:
    """Write what *plan* changes under *root*."""
    for path, text in plan.files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    for path in plan.executables:
        mode = (root / path).stat().st_mode
        (root / path).chmod(mode | S_IXUSR | S_IXGRP | S_IXOTH)


def _with_changes(source: ProjectSource, changes: _Changes) -> ProjectSource:
    """Return *source* as the changes leave it, a new file counted as tracked."""
    return replace(
        source,
        texts=changes.files,
        tracked=source.tracked | {path.as_posix() for path in changes.files},
        executables=source.executables
        | {path.as_posix() for path in changes.executables},
    )


def _identity(finding: SetupFinding) -> tuple[Path, str, str]:
    """Return what makes *finding* the same one once its line has moved."""
    return finding.path, finding.rule, finding.subject


def _apply(root: Path, changes: _Changes, finding: SetupFinding) -> _Changes:
    """Return *changes* with *finding*'s fix made, unchanged when it has none."""
    match finding.fix:
        case None:
            return changes
        case MakeExecutable():
            return replace(
                changes,
                executables=changes.executables | {finding.path},
            )
        case fix:
            path = VSCODE_EXTENSIONS if isinstance(fix, Recommend) else finding.path
            text = changes.files.get(path)
            current = text if text is not None else _read(root / path)
            edited = _edit(path, current, fix)
            return (
                changes
                if edited is None or edited == current
                else replace(changes, files={**changes.files, path: edited})
            )


def _read(path: Path) -> str:
    """Return the text of *path*, empty when there is no such file."""
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _edit(path: Path, text: str, fix: TextFix) -> str | None:
    """Return *text*, *path*'s, with *fix* made, None when it cannot be made safely."""
    match fix:
        case SetValue() | AddItem():
            return (
                _edit_toml(text, fix)
                if path.suffix == ".toml"
                else _edit_json(text, fix)
            )
        case ReplaceItem() | RemoveItem():
            return _edit_json(text, fix)
        case Recommend(extension):
            return jsonedit.add_item(text or "{}\n", editor.RECOMMENDATIONS, extension)
        case SyncExtensions(recommended):
            return extensionedit.with_extensions(text, recommended)
        case EnablePlugins(plugins):
            return plugin.with_project_plugins(text or None, plugins)
        case MoveToTy():
            return typechecker.with_ty(text)
        case SetYamlKey(key, value):
            return yamledit.set_top_level(text, key, value)
        case AddUvUpdates():
            return yamledit.add_uv_updates(text)
        case DisableVersionUpdates():
            return yamledit.disable_version_updates(text)
        case AddLine() | SetShebang() | AddAfterHeader():
            return _edit_lines(text, fix)


def _edit_toml(text: str, fix: SetValue | AddItem) -> str | None:
    match fix:
        case SetValue(keys, value):
            return tomledit.set_value(text, keys, value, before=BEGIN_PREFIX)
        case AddItem(keys, item):
            return tomledit.add_item(text, keys, item, before=BEGIN_PREFIX)


def _edit_json(
    text: str,
    fix: SetValue | AddItem | ReplaceItem | RemoveItem,
) -> str | None:
    match fix:
        case SetValue(keys, value):
            return jsonedit.set_value(text, keys, value)
        case AddItem(keys, item):
            return jsonedit.add_item(text, keys, item)
        case ReplaceItem(keys, item, by):
            return jsonedit.replace_item(text, keys, item, by)
        case RemoveItem(keys, item):
            return jsonedit.remove_item(text, keys, item)


def _edit_lines(text: str, fix: AddLine | SetShebang | AddAfterHeader) -> str:
    match fix:
        case AddLine(line):
            ending = "" if not text or text.endswith("\n") else "\n"
            return f"{text}{ending}{line}\n"
        case SetShebang(shebang):
            _, _, rest = text.partition("\n")
            return f"{shebang}\n{rest}"
        case AddAfterHeader(line):
            return _after_header(text, line)


def _after_header(text: str, line: str) -> str:
    """Return *text* with *line* under the comments it opens with."""
    lines = text.splitlines(keepends=True)
    end = next(
        (number for number, found in enumerate(lines) if not found.startswith("#")),
        len(lines),
    )
    head = "".join(lines[:end])
    separator = "" if head.endswith("\n") else "\n"
    return f"{head}{separator}{line}\n{''.join(lines[end:])}"
