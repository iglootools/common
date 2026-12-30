"""What every sub-command shares: the invocation, output, the project and preflight."""

import os
import shlex
import threading
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path, PurePosixPath
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
)
from rich.text import Text

from iglootools import process
from iglootools.docs.sections import SectionError, SectionErrorKind
from iglootools.github.client import (
    GitHub,
    GitHubError,
    Repository,
    origin_repository,
    parse_slug,
    resolve_token,
)
from iglootools.preflight import requirements
from iglootools.preflight.output import format_status
from iglootools.project import (
    Project,
    ProjectError,
    ProjectErrorKind,
    Settings,
    load_project,
    load_settings,
)
from iglootools.rules import Rule
from iglootools.versions import InvalidVersionError, Version, parse_version
from iglootools.workspace.location import (
    ENVIRONMENT_VARIABLE,
    SENTINEL,
    WorkspaceError,
    WorkspaceErrorKind,
    WorkspaceSource,
    resolve_workspace,
)

console = Console(highlight=False)


class OutputFormat(StrEnum):
    """What a command that prints a result prints it as."""

    HUMAN = auto()
    JSON = auto()


CHECK_OPTION = Annotated[
    bool,
    typer.Option(
        "--check",
        help="Exit 1 if the document is out of date; change nothing.",
    ),
]
OUTPUT_OPTION = Annotated[
    OutputFormat,
    typer.Option("--output", "-o", help="Print the result as human text or JSON."),
]
FILE_OPTION = Annotated[
    Path | None,
    typer.Option("--file", "-f", help="Write the result to this file, not stdout."),
]
DRY_RUN_OPTION = typer.Option(
    "--dry-run",
    "-n",
    help="Say what would be done, change nothing.",
)


def emit(text: str, file: Path | None) -> None:
    """Write *text* to *file*, as UTF-8 with a final newline, or print it as is."""
    if file is None:
        say(text)
    else:
        file.write_text(f"{text}\n", encoding="utf-8")


err_console = Console(stderr=True, highlight=False)


@dataclass(frozen=True)
class Invocation:
    """What the root command was given, shared with every subcommand."""

    root: Path


class MissingInvocationError(RuntimeError):
    """The root callback did not store an Invocation before a subcommand ran."""

    def __init__(self, obj: object) -> None:
        """Build the error from what ctx.obj held instead of an Invocation."""
        super().__init__(f"root callback did not run: ctx.obj is {obj!r}")
        self.obj = obj


def invocation(ctx: typer.Context) -> Invocation:
    """
    Return what the root command stored for *ctx*'s sub-command.

    Raises MissingInvocationError when the root callback did not run.
    """
    match ctx.find_root().obj:
        case Invocation() as found:
            return found
        case other:
            raise MissingInvocationError(other)


def relative_path(path: Path, root: Path) -> Path:
    """Return *path* relative to *root* when it is inside it, as given otherwise."""
    return path.relative_to(root) if path.is_relative_to(root) else path


def say(text: str | Text) -> None:
    """
    Print plain text, or styled Text, as is.

    No markup, because paths and names may contain square brackets, which Rich would
    read as tags and drop. No wrapping, because a path broken across two lines can no
    longer be copied and pasted.
    """
    console.print(text, markup=False, soft_wrap=True)


def warn(text: str | Text) -> None:
    """
    Print plain text, or styled Text, to stderr, as say() does to stdout.

    While a spinner or progress bar is on screen, prints through the console drawing
    it instead, so the line lands above the display rather than across it: a Rich
    console writes past the display's redirection of stderr. Both streams are then
    the same terminal, as nothing is drawn otherwise.
    """
    (console if _drawing.is_set() else err_console).print(
        text,
        markup=False,
        soft_wrap=True,
    )


def version_or_exit(text: str) -> Version:
    """Return the release *text* names as X.Y.Z, or exit 2 saying it names none."""
    try:
        return parse_version(text)
    except InvalidVersionError as error:
        warn(f"Give the version as X.Y.Z, not {error.text!r}.")
        raise typer.Exit(2) from error


def write_or_check(
    path: Path,
    current: str,
    wanted: str,
    *,
    name: str,
    task: str,
    check: bool,
    shown: Path | PurePosixPath | None = None,
) -> None:
    """
    Write *wanted*, a document with its generated part *name*, over *path*; say so.

    With *check*, change nothing, and exit 1 when *current* differs, naming the mise
    *task* that regenerates it. *shown* is what the messages call the document, *path*
    by default.
    """
    where = shown or path
    match check, wanted == current:
        case _, True:
            say(f"The {name} in {where} is up to date.")
        case True, False:
            warn(
                f"The {name} in {where} is out of date."
                f" Run `mise run {task}` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            path.write_text(wanted, encoding="utf-8")
            say(f"Updated the {name} in {where}.")


def describe_section_error(
    error: SectionError,
    document: Path | PurePosixPath,
    name: str,
) -> str:
    """Say why the *name* does not fit in *document*, and what to change there."""
    match error.kind:
        case SectionErrorKind.MARKERS_MISSING:
            return (
                f"{document} lacks the markers the {name} goes between: add"
                f" {error.begin_marker}, then {error.end_marker}, where it goes."
            )
        case SectionErrorKind.MARKERS_REPEATED:
            return (
                f"{document} has the markers the {name} goes between more than once:"
                f" keep one {error.begin_marker} and one {error.end_marker}."
            )


_drawing = threading.Event()
"""Set while a spinner or progress bar is on screen."""


class Mark(StrEnum):
    """How one item of a batch ended, as the coloured symbol before its line."""

    OK = auto()
    WARNING = auto()
    FAILED = auto()
    SKIPPED = auto()


_NAMES_SHOWN = 3
"""How many of the names a progress bar waits on it shows beside it."""

_SYMBOLS = {
    Mark.OK: "✓",
    Mark.WARNING: "⚠",
    Mark.FAILED: "✗",
    Mark.SKIPPED: "\N{EN DASH}",
}
_STYLES = {
    Mark.OK: "green",
    Mark.WARNING: "dark_orange",
    Mark.FAILED: "red",
    Mark.SKIPPED: "dim",
}


def marked(mark: Mark, text: str | Text, *, indent: int = 0) -> Text:
    """
    Return *text* after *mark*'s coloured symbol, *indent* levels of two spaces in.

    Text never reads its content as markup, so names and reasons print as they are.
    """
    return Text.assemble(
        "  " * indent,
        (_SYMBOLS[mark], _STYLES[mark]),
        " ",
        text,
    )


def styled(text: str, mark: Mark) -> Text:
    """Return *text* in *mark*'s colour, without the symbol: a table cell, say."""
    return Text(text, style=_STYLES[mark])


def tally(counts: Sequence[tuple[int, str, Mark]]) -> Text:
    """
    Return a summary such as "3 passed, 1 failed", from (count, label, mark) triples.

    A count above zero takes its mark's colour, so a failure stands out at the end of a
    long run; a zero is left plain.
    """
    parts = [
        Text(f"{count} {label}", style=_STYLES[mark] if count else "")
        for count, label, mark in counts
    ]
    return Text(", ").join(parts)


def _is_interactive() -> bool:
    """
    Tell whether progress may be drawn: stdout and stderr both on a terminal.

    A live display redirects both streams through itself while it runs, so with either
    sent to a file or a pipe it would carry that stream's lines to the terminal
    instead.
    """
    return console.is_terminal and err_console.is_terminal


@contextmanager
def spinning(description: str) -> Generator[None]:
    """
    Show a spinner and *description*, plain text, while the block runs, then clear it.

    For one slow step with no count to show; draws nothing off a terminal.
    """
    if not _is_interactive():
        yield
        return
    with console.status(Text(description)), _drawn():
        yield


@contextmanager
def progress(
    description: str,
    names: Sequence[str],
) -> Generator[Callable[[str], None]]:
    """
    Show a bar over *names* while the block runs, then clear it; yield `done(name)`.

    Each call to `done` advances the bar by the item *name*. Beside the bar are the
    names not done yet, so a run waiting on one slow repository says which. Lines
    printed through say() or warn() meanwhile appear above the bar. Safe to call from
    worker threads; draws nothing off a terminal, and yields a `done` that does nothing.
    """
    if not _is_interactive() or not names:
        yield lambda _name: None
        return
    left = dict.fromkeys(names)
    lock = threading.Lock()
    bar = Progress(
        SpinnerColumn(),
        TextColumn("{task.description}", markup=False),
        BarColumn(),
        MofNCompleteColumn(),
        TextColumn("{task.fields[left]}", style="dim", markup=False),
        console=console,
        transient=True,
    )

    def waiting_on() -> str:
        shown = list(left)[:_NAMES_SHOWN]
        more = len(left) - len(shown)
        return ", ".join(shown) + (f" and {more} more" if more else "")

    task = bar.add_task(description, total=len(names), left=waiting_on())

    def done(name: str) -> None:
        with lock:
            left.pop(name, None)
            bar.update(task, advance=1, left=waiting_on())

    with bar, _drawn():
        yield done


@contextmanager
def _drawn() -> Generator[None]:
    """Mark a spinner or progress bar as on screen while the block runs."""
    _drawing.set()
    try:
        yield
    finally:
        _drawing.clear()


def project(ctx: typer.Context) -> Project:
    """
    Return the project under --root.

    Exits 1, saying what is wrong with its pyproject.toml, when it cannot be loaded.
    """
    root = invocation(ctx).root
    try:
        return load_project(root)
    except ProjectError as error:
        warn(_describe_project_error(error, root))
        raise typer.Exit(1) from None


def tool_settings(ctx: typer.Context) -> Settings:
    """
    Return what the checks run, from `[tool.iglootools]` under --root.

    Exits 1, saying which setting is wrong, when one has the wrong shape.
    """
    root = invocation(ctx).root
    try:
        return load_settings(root)
    except ProjectError as error:
        warn(_describe_project_error(error, root))
        raise typer.Exit(1) from None


def _describe_project_error(error: ProjectError, root: Path) -> str:
    where = relative_path(error.path, root)
    match error.kind:
        case ProjectErrorKind.NO_PYPROJECT:
            return (
                f"{where} not found. Run iglootools from the project root, "
                "or pass --root."
            )
        case ProjectErrorKind.NO_PROJECT_NAME:
            return (
                f"{where} has no [project] name. Set [tool.iglootools] package to the "
                "import name of the project's package."
            )
        case ProjectErrorKind.INVALID_SETTING:
            return (
                f"{where}: {error.setting} in [tool.iglootools] has a wrong type or"
                " value. What each setting takes is in iglootools/common's"
                " guidelines/project-setup/iglootools-cli.md."
            )
        case ProjectErrorKind.UNKNOWN_SETTING:
            return (
                f"{where}: [tool.iglootools] has no setting {error.setting}. Every "
                "setting is listed in iglootools/common's "
                "guidelines/project-setup/iglootools-cli.md."
            )


def ensure(ctx: typer.Context, needed: Sequence[requirements.Requirement]) -> None:
    """
    Exit 1, saying how to fix each, unless every one of *needed* is met.

    Called by a subsystem's commands before their first change, so a missing tool stops
    them before any branch, pull request or tag exists.
    """
    missing = [
        result
        for result in requirements.check(
            needed,
            invocation(ctx).root,
            environ=os.environ,
        )
        if not result.ok
    ]
    for result in missing:
        warn(
            f"Missing {result.requirement.name} ({format_status(result)}): it "
            f"{result.requirement.purpose}. Fix: {result.requirement.fix}.",
        )
    if missing:
        warn("Run `iglootools preflight` to check everything.")
        raise typer.Exit(1)


def tool_runner() -> process.Run:
    """Return what runs a checkout's own tools: captured, without our environment."""
    return process.captured(process.child_environment(os.environ))


def resolve_workspace_or_exit(
    root: Path,
    *,
    announce: Callable[[str], None] = say,
) -> Path:
    """Return the workspace, saying what named it; exit 2, saying how to name one."""
    try:
        found = resolve_workspace(root, environ=os.environ)
    except WorkspaceError as error:
        warn(_describe_workspace_error(error))
        raise typer.Exit(2) from None
    named_by = {
        WorkspaceSource.ENVIRONMENT: f"${ENVIRONMENT_VARIABLE}",
        WorkspaceSource.SENTINEL: f"its {SENTINEL} directory",
    }[found.source]
    announce(f"Workspace: {found.path} (from {named_by}).")
    return found.path


def _describe_workspace_error(error: WorkspaceError) -> str:
    """Say why there is no workspace, and how to name one, with a path to copy."""
    # The projects most likely sit beside common, so its parent is the suggestion.
    suggested = shlex.quote(str(error.start.parent))
    # The directory first and always: an agent's shell, or an editor's task runner,
    # does not read the shell profile the variable lives in, so it sees only the
    # directory.
    mark = (
        "Mark the directory your iglootools projects are checked out in:\n"
        f"  mkdir -p {suggested}/{SENTINEL}"
    )
    override = (
        f"Optionally, to point a shell at another workspace, set "
        f"{ENVIRONMENT_VARIABLE}, which wins over the directory:\n"
        f"  export {ENVIRONMENT_VARIABLE}={suggested}"
    )
    match error.kind:
        case WorkspaceErrorKind.NOT_FOUND:
            return (
                f"No iglootools workspace: neither {error.start} nor any directory "
                f"above it holds a {SENTINEL} directory, and "
                f"${ENVIRONMENT_VARIABLE} is not set.\n{mark}\n{override}"
            )
        case WorkspaceErrorKind.RELATIVE:
            return (
                f"${ENVIRONMENT_VARIABLE} is {error.configured!r}, a relative path. "
                f"Set it to an absolute one, or unset it to use the {SENTINEL} "
                f"directory:\n  export {ENVIRONMENT_VARIABLE}={suggested}\n{mark}"
            )
        case WorkspaceErrorKind.NOT_A_DIRECTORY:
            return (
                f"${ENVIRONMENT_VARIABLE} is {error.configured!r}, which is not a "
                f"directory. Point it at the workspace, or unset it to use the "
                f"{SENTINEL} directory.\n{mark}"
            )


REPO_OPTION = typer.Option(
    "--repo",
    help="owner/name of the repository; default: the origin remote.",
)


def _repository(ctx: typer.Context, slug: str | None) -> Repository:
    if slug is not None:
        match parse_slug(slug):
            case None:
                warn(f"--repo takes owner/name, not {slug!r}.")
                raise typer.Exit(2)
            case repository:
                return repository
    try:
        return origin_repository(invocation(ctx).root)
    except GitHubError as error:
        warn(f"{error.detail}.")
        raise typer.Exit(2) from None


def github_session(ctx: typer.Context, slug: str | None) -> tuple[Repository, GitHub]:
    """
    Return the repository to work on and an authenticated client.

    Exits 2, saying why, when either cannot be had.
    """
    return _repository(ctx, slug), github_client(ctx)


def github_client(ctx: typer.Context) -> GitHub:
    """Return a GitHub client with the user's token; exit 2 when there is none."""
    try:
        return GitHub(resolve_token(invocation(ctx).root, environ=os.environ))
    except GitHubError as error:
        warn(f"No GitHub token: {error.detail}.")
        raise typer.Exit(2) from None


RULES_HEADER = "Rules, in iglootools/common:"
_RULE_SEPARATOR = " › "


def rules_epilog(*rules: Rule) -> str:
    """
    Return the epilog that ends a command's --help with the sections it applies.

    Click's no-rewrap marker, a backspace alone on the first line, keeps the lines
    apart, and the escaping keeps Rich from reading a heading's `[tool.iglootools]` as
    markup and dropping it. The command table reads the rules back with
    parse_rules_epilog.
    """
    return "\n".join(
        [
            "\b",
            RULES_HEADER,
            *(
                f"  {rule.document}{_RULE_SEPARATOR}{escape(rule.heading)}"
                for rule in rules
            ),
        ],
    )


def parse_rules_epilog(epilog: str) -> tuple[Rule, ...]:
    """Return the rules an epilog from rules_epilog names; none for any other text."""
    lines = epilog.splitlines()
    if RULES_HEADER not in lines:
        return ()
    else:
        return tuple(
            Rule(PurePosixPath(document), heading.replace("\\[", "["))
            for document, heading in (
                line.strip().split(_RULE_SEPARATOR, 1)
                for line in lines[lines.index(RULES_HEADER) + 1 :]
                if _RULE_SEPARATOR in line
            )
        )
