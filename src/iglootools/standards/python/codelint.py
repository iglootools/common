"""
The rules of the guidelines that ruff has no check for, read from the AST.

Each rule parses a tracked Python file and returns findings as values, worded by the
CLI: a data class left mutable (python.md), a network call with no timeout
(general.md), an exit code outside 0, 1 and 2, an output or file option without its
short form (cli.md), and an import that a published package does not declare
(python-tooling.md). A finding is silenced by a comment naming the rule and the
reason, on its line or the line above (iglootools.foundation.ignorecomments):

    @dataclass  # iglootools: ignore=frozen-dataclass <reason>
"""

import ast
import io
import tokenize
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path

from iglootools.foundation import ignorecomments
from iglootools.standards.python.declaredimports import (
    PublishedPackage,
    undeclared_imports,
)


class CodeRule(StrEnum):
    """A rule of the guidelines a Python file breaks."""

    FROZEN_DATACLASS = auto()
    EXIT_CODE = auto()
    NETWORK_TIMEOUT = auto()
    OUTPUT_OPTION = auto()
    UNDECLARED_IMPORT = auto()
    INVALID_IGNORE = auto()
    SYNTAX_ERROR = auto()


@dataclass(frozen=True)
class CodeFinding:
    """A broken rule, at a line (1-based) of a file relative to the project's root."""

    path: Path
    line: int
    rule: CodeRule
    subject: str
    expected: str | None = None


EXIT_CODES = frozenset({0, 1, 2})
"""cli.md › Exit with 0, 1 or 2."""

EXITS = frozenset({"Exit", "exit", "SystemExit"})
"""`typer.Exit`, `sys.exit` and `SystemExit`, by the name a call ends in."""

TIMEOUT_POSITION = {
    "urlopen": 2,
    "create_connection": 1,
    "HTTPConnection": 2,
    "HTTPSConnection": 2,
}
"""Each network call with no default timeout, and where `timeout` sits positionally."""

SHORT_OPTIONS = {"--output": "-o", "--file": "-f"}
"""cli.md › Select the output format with `-o/--output`, a file with `-f/--file`."""

_ERROR_SUFFIXES = ("Error", "Exception", "Exit", "Warning")


def check_files(
    files: Mapping[Path, str],
    published: PublishedPackage | None = None,
) -> list[CodeFinding]:
    """
    Return what *files*, each path to its source, break, less what is silenced.

    The imports of the *published* package are checked too, when it is given.
    """
    return [
        finding
        for path, source in files.items()
        for finding in _check_file(path, source, published)
    ]


def _check_file(
    path: Path,
    source: str,
    published: PublishedPackage | None,
) -> list[CodeFinding]:
    known = set(CodeRule)
    ignores = ignorecomments.find(comment_lines(source))
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as error:
        return [CodeFinding(path, error.lineno or 1, CodeRule.SYNTAX_ERROR, str(error))]
    return [
        *(
            finding
            for finding in check_tree(path, tree, published)
            if not ignorecomments.silences(ignores, finding.rule, finding.line, known)
        ),
        *(
            CodeFinding(path, ignore.line, CodeRule.INVALID_IGNORE, ignore.rule)
            for ignore in ignorecomments.invalid(ignores, known)
        ),
    ]


def comment_lines(source: str) -> list[str]:
    """
    Return *source*'s lines with only their comments, so strings hide no ignore.

    A comment alone on its line keeps its place; one after code is kept after a
    stand-in for the code, so it still covers its own line.
    """
    rows = range(1, len(source.splitlines()) + 1)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError, SyntaxError:
        return ["" for _ in rows]
    comments = {
        token.start[0]: f"code {token.string}"
        if token.line[: token.start[1]].strip()
        else token.string
        for token in tokens
        if token.type == tokenize.COMMENT
    }
    return [comments.get(row, "") for row in rows]


def check_tree(
    path: Path,
    tree: ast.AST,
    published: PublishedPackage | None = None,
) -> Iterator[CodeFinding]:
    """Yield what the parsed module *tree*, read from *path*, breaks."""
    if published is not None:
        for line, module in undeclared_imports(path, tree, published):
            yield CodeFinding(path, line, CodeRule.UNDECLARED_IMPORT, module)
    for node in ast.walk(tree):
        match node:
            case ast.ClassDef():
                yield from check_dataclass(path, node)
            case ast.Call():
                yield from check_exit(path, node)
                yield from check_timeout(path, node)
                yield from check_options(path, node)
            case _:
                pass


def _name(node: ast.expr) -> str | None:
    """Return the last name of a dotted name, `exit` for `sys.exit`."""
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.Call(func=func):
            return _name(func)
        case _:
            return None


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


def check_dataclass(path: Path, node: ast.ClassDef) -> Iterator[CodeFinding]:
    """
    Report a `@dataclass` that is not `frozen=True`.

    An exception is a plain class, so a data class deriving from one is left alone
    (python.md › Freeze every data class, but write exceptions as plain classes).
    """
    if any((_name(base) or "").endswith(_ERROR_SUFFIXES) for base in node.bases):
        return
    for decorator in node.decorator_list:
        if _name(decorator) != "dataclass":
            continue
        frozen = (
            _keyword(decorator, "frozen") if isinstance(decorator, ast.Call) else None
        )
        if not (isinstance(frozen, ast.Constant) and frozen.value is True):
            yield CodeFinding(
                path,
                decorator.lineno,
                CodeRule.FROZEN_DATACLASS,
                node.name,
                expected="@dataclass(frozen=True)",
            )


def check_exit(path: Path, call: ast.Call) -> Iterator[CodeFinding]:
    """Report an exit with a literal code other than 0, 1 or 2."""
    if _name(call.func) not in EXITS:
        return
    code = call.args[0] if call.args else _keyword(call, "code")
    if (
        isinstance(code, ast.Constant)
        and isinstance(code.value, int)
        and not isinstance(code.value, bool)
        and code.value not in EXIT_CODES
    ):
        yield CodeFinding(path, call.lineno, CodeRule.EXIT_CODE, str(code.value))


def check_timeout(path: Path, call: ast.Call) -> Iterator[CodeFinding]:
    """Report a network call that waits for ever, given no timeout."""
    name = _name(call.func)
    if name not in TIMEOUT_POSITION:
        return
    if _keyword(call, "timeout") is None and len(call.args) <= TIMEOUT_POSITION[name]:
        yield CodeFinding(path, call.lineno, CodeRule.NETWORK_TIMEOUT, name)


def check_options(path: Path, call: ast.Call) -> Iterator[CodeFinding]:
    """Report an `--output` or `--file` option declared without its short form."""
    if _name(call.func) != "Option":
        return
    names = {
        arg.value
        for arg in call.args
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
    }
    for long, short in SHORT_OPTIONS.items():
        if long in names and short not in names:
            yield CodeFinding(
                path,
                call.lineno,
                CodeRule.OUTPUT_OPTION,
                long,
                expected=f"{short}/{long}",
            )


def python_files(tracked: Iterable[str]) -> list[str]:
    """Return the tracked Python files, sorted."""
    return sorted(path for path in tracked if path.endswith(".py"))
