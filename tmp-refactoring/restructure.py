"""
Move Python modules, or some of a module's top-level names, and rewrite every use.

    python tmp-refactoring/restructure.py move OLD NEW [OLD NEW ...]
    python tmp-refactoring/restructure.py extract SOURCE TARGET DOC NAME [NAME ...]

`layout.py` runs both for the moves this branch makes.

Modules are dotted (`iglootools.github.merge`, `tests.github.test_merge`). `move` also
renames each module's path wherever a tracked document or configuration file names it.
`extract` appends to TARGET when it exists, and leaves the imports it made useless to
`ruff check --fix --select F401,I001`.
"""

import ast
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

PACKAGE_DOCS = {
    "cli": "The commands of this domain, and what they share.",
    "repo": "The commands of `iglootools repo` that are this domain's.",
    "workspace": "The commands of `iglootools workspace` that are this domain's.",
}
"""What the packages of a domain's commands are, by name."""

TEXT_SUFFIXES = {".md", ".toml", ".template", ".yml", ".yaml"}


@dataclass(frozen=True)
class Edit:
    """Replace the characters from *start* to *end* with *text*."""

    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Names:
    """The *names* that leave module *source* for module *target*; None for all."""

    source: str
    target: str
    names: frozenset[str] | None = None

    def holds(self, name: str) -> bool:
        """Tell whether *name* leaves with this move."""
        return self.names is None or name in self.names


def tracked() -> list[Path]:
    """List the files git tracks or would, less this script's and the past decisions."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [
        path
        for line in dict.fromkeys(listed.splitlines())
        if (path := Path(line)).is_file()
        and path.parts[0] != "tmp-refactoring"
        and path.name != "architecture-decision-record.md"  # Decisions stay as made.
    ]


def module_path(module: str) -> Path:
    """Return the file of *module*, which need not exist yet."""
    base = Path("src" if module.startswith("iglootools") else ".")
    path = base.joinpath(*module.split("."))
    package = path / "__init__.py"
    return package if package.is_file() else path.with_suffix(".py")


def leaf(module: str) -> str:
    """Return the last part of a dotted name."""
    return module.rpartition(".")[2]


def parent(module: str) -> str:
    """Return a dotted name without its last part."""
    return module.rpartition(".")[0]


def apply(text: str, edits: Iterable[Edit]) -> str:
    """Return *text* with *edits*, which do not overlap, made from the end."""
    for edit in sorted(edits, key=lambda e: e.start, reverse=True):
        text = text[: edit.start] + edit.text + text[edit.end :]
    return text


class Offsets:
    """Turns the line and UTF-8 column of a syntax node into a character offset."""

    def __init__(self, text: str) -> None:
        """Index the lines of *text*."""
        self.lines = text.splitlines(keepends=True)
        self.starts = [0]
        for line in self.lines:
            self.starts.append(self.starts[-1] + len(line))

    def at(self, line: int, column: int) -> int:
        """Return the offset of *column*, in bytes, on the 1-based *line*."""
        before = self.lines[line - 1].encode()[:column].decode()
        return self.starts[line - 1] + len(before)

    def span(self, node: ast.stmt | ast.expr) -> tuple[int, int]:
        """Return where *node* starts and ends."""
        return (
            self.at(node.lineno, node.col_offset),
            self.at(node.end_lineno or node.lineno, node.end_col_offset or 0),
        )


def bound_names(tree: ast.Module) -> set[str]:
    """Return every name the module binds or reads, anywhere in it."""
    return {
        name
        for node in ast.walk(tree)
        for name in (
            [node.id]
            if isinstance(node, ast.Name)
            else [node.arg]
            if isinstance(node, ast.arg)
            else [node.name]
            if isinstance(node, ast.FunctionDef | ast.ClassDef)
            else [a.asname or a.name for a in node.names]
            if isinstance(node, ast.ImportFrom)
            else []
        )
    }


def render_import(module: str, aliases: Iterable[ast.alias]) -> str:
    """Return a `from` import of *aliases*, one line however long."""
    names = ", ".join(
        f"{a.name} as {a.asname}" if a.asname and a.asname != a.name else a.name
        for a in aliases
    )
    return f"from {module} import {names}"


def rewrite_imports(text: str, moves: list[Names]) -> str:
    """Point the imports of a Python file, and the names they bind, at the moves."""
    tree = ast.parse(text)
    offsets = Offsets(text)
    taken = bound_names(tree)
    edits: list[Edit] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        kept: list[ast.alias] = []
        added: list[str] = []
        for alias in node.names:
            dotted = f"{node.module}.{alias.name}"
            for move in moves:
                if node.module == move.source and move.holds(alias.name):
                    added.append(render_import(move.target, [alias]))
                    break
                if dotted == move.source and _reached(tree, alias, move):
                    local = alias.asname or alias.name
                    renamed = _local_name(move, alias, taken, local)
                    added.append(
                        render_import(
                            parent(move.target),
                            [ast.alias(leaf(move.target), renamed)],
                        ),
                    )
                    edits += _rename_uses(tree, offsets, local, renamed, move)
                    if move.names is not None:
                        kept.append(alias)
                        continue
                    break
            else:
                if alias not in kept:
                    kept.append(alias)
        if added:
            lines = [render_import(node.module, kept)] if kept else []
            indent = " " * node.col_offset
            start, end = offsets.span(node)
            edits.append(
                Edit(start, end, f"\n{indent}".join(dict.fromkeys([*lines, *added]))),
            )
    return apply(text, edits)


def _local_name(move: Names, alias: ast.alias, taken: set[str], local: str) -> str:
    """Return what the target is called in a file, clear of the names it uses."""
    if move.names is None and alias.asname:
        return local
    wanted = leaf(move.target)
    stays = move.names is not None and wanted == local
    if not stays and (wanted == local or wanted not in taken):
        return wanted
    return f"{leaf(parent(move.target))}_{wanted}"


def _rename_uses(
    tree: ast.Module,
    offsets: Offsets,
    local: str,
    renamed: str,
    move: Names,
) -> list[Edit]:
    return [
        Edit(*offsets.span(node.value), renamed)
        for node in _uses(tree, local, move)
        if local != renamed
    ]


def _reached(tree: ast.Module, alias: ast.alias, move: Names) -> bool:
    """Tell whether an import of the module moved from needs one of the target."""
    return move.names is None or bool(_uses(tree, alias.asname or alias.name, move))


def _uses(tree: ast.Module, local: str, move: Names) -> list[ast.Attribute]:
    """Return where a file reads a name *move* moves from its module, as *local*."""
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == local
        and move.holds(node.attr)
    ]


def rewrite_everywhere(moves: list[Names]) -> None:
    """Rewrite every tracked file that uses what *moves* move."""
    for path in tracked():
        if path.suffix != ".py" and path.suffix not in TEXT_SUFFIXES:
            continue
        before = path.read_text(encoding="utf-8")
        text = rewrite_imports(before, moves) if path.suffix == ".py" else before
        for move in moves:
            text = _rewrite_mentions(text, move)
        if text != before:
            path.write_text(text, encoding="utf-8")


def _rewrite_mentions(text: str, move: Names) -> str:
    """Rewrite the dotted names and, for a whole module, the paths *text* mentions."""
    if move.names is None:
        text = re.sub(
            rf"(?<![\w.]){re.escape(move.source)}(?!\w)",
            move.target,
            text,
        )
        # From `src`: without it, `iglootools/demo/` is a repository.
        root = "src/" if move.source.startswith("iglootools") else ""
        old, new = (root + m.replace(".", "/") for m in (move.source, move.target))
        return re.sub(rf"(?<!\w){re.escape(old)}(?=\.py\b|/)", new, text)
    for name in move.names:
        text = re.sub(
            rf"(?<![\w.]){re.escape(f'{move.source}.{name}')}(?!\w)",
            f"{move.target}.{name}",
            text,
        )
    return text


def move_modules(renames: Mapping[str, str]) -> None:
    """Move each module or package of *renames*, then rewrite every use."""
    for old, new in renames.items():
        source = module_path(old)
        package = source.name == "__init__.py"
        source = source.parent if package else source
        target = (
            source.parents[len(old.split(".")) - 1].joinpath(*new.split("."))
            if package
            else Path("src" if new.startswith("iglootools") else ".").joinpath(
                *new.split("."),
            )
        )
        target = target if package else target.with_suffix(".py")
        _ensure_package(target.parent)
        subprocess.run(["git", "mv", str(source), str(target)], check=True)
    rewrite_everywhere([Names(old, new) for old, new in renames.items()])


def _ensure_package(directory: Path) -> None:
    init = directory / "__init__.py"
    if init.exists() or directory in {Path("src"), Path("tests")}:
        return
    _ensure_package(directory.parent)
    directory.mkdir(parents=True, exist_ok=True)
    said = f'"""{PACKAGE_DOCS.get(directory.name, directory.name)}"""\n'
    said = "" if directory.parts[0] == "tests" else said
    init.write_text(said, encoding="utf-8")
    subprocess.run(["git", "add", str(init)], check=True)


def _defined(node: ast.stmt) -> set[str]:
    match node:
        case ast.FunctionDef(name=name) | ast.ClassDef(name=name):
            return {name}
        case ast.TypeAlias(name=ast.Name(id=name)):
            return {name}
        case ast.AnnAssign(target=ast.Name(id=name)):
            return {name}
        case ast.Assign(targets=targets):
            return {t.id for t in targets if isinstance(t, ast.Name)}
        case _:
            return set()


def _is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _statement_lines(tree: ast.Module, text: str) -> list[tuple[set[str], int, int]]:
    """Return each statement's names and lines, with its comments and docstring."""
    lines = text.splitlines()
    found: list[tuple[set[str], int, int]] = []
    for node in tree.body:
        end = node.end_lineno or node.lineno
        if _is_docstring(node) and found and found[-1][0]:
            found[-1] = (found[-1][0], found[-1][1], end)
            continue
        decorators = getattr(node, "decorator_list", [])
        start = min([node.lineno, *(d.lineno for d in decorators)])
        while start > 1 and lines[start - 2].startswith("#"):
            start -= 1
        found.append((_defined(node), start, end))
    return found


def _reads(text: str) -> set[str]:
    """Return the names *text* reads, less the parameters of the function around."""
    return _names_read(ast.parse(text), frozenset())


def _names_read(node: ast.AST, parameters: frozenset[str]) -> set[str]:
    if isinstance(node, ast.Name):
        reads = isinstance(node.ctx, ast.Load) and node.id not in parameters
        return {node.id} if reads else set()
    if isinstance(node, ast.FunctionDef):
        arguments = [n.arg for n in ast.walk(node.args) if isinstance(n, ast.arg)]
        parameters = parameters | frozenset(arguments)
    return {
        name
        for child in ast.iter_child_nodes(node)
        for name in _names_read(child, parameters)
    }


def extract(source: str, target: str, doc: str, names: frozenset[str]) -> None:
    """Move *names* from module *source* to *target*, then rewrite every use."""
    path, target_path = module_path(source), module_path(target)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    statements = _statement_lines(ast.parse(text), text)
    defined = {name for found, _, _ in statements for name in found}
    if missing := names - defined:
        said = f"not in {source}: {', '.join(sorted(missing))}"
        raise SystemExit(said)
    moved = [(start, end) for found, start, end in statements if found & names]
    body = "\n\n\n".join("\n".join(lines[start - 1 : end]) for start, end in moved)
    taken = {line for start, end in moved for line in range(start, end + 1)}
    rest = "\n".join(line for n, line in enumerate(lines, 1) if n not in taken) + "\n"
    left, needed = sorted(_reads(body) & (defined - names)), _reads(rest) & names
    if left and needed:
        said = f"{target} and {source} would need each other: {left}, {sorted(needed)}"
        raise SystemExit(said)
    imports = "\n".join(
        ast.unparse(node)
        for node in ast.parse(text).body
        if isinstance(node, ast.Import | ast.ImportFrom)
        and getattr(node, "module", None) != target
    )
    if left:
        imports += f"\nfrom {source} import {', '.join(left)}"
    if needed:
        rest = _with_imports(rest, f"from {target} import {', '.join(sorted(needed))}")
    path.write_text(rest, encoding="utf-8")
    _write_target(target_path, doc, imports, body)
    rewrite_everywhere([Names(source, target, names)])


def _write_target(path: Path, doc: str, imports: str, body: str) -> None:
    """Append *body* to the module at *path*, which *doc* starts when it is new."""
    _ensure_package(path.parent)
    if path.exists():
        whole = _with_imports(path.read_text(encoding="utf-8"), imports).rstrip()
    else:
        whole = f'"""{doc}"""\n\n{imports}' if doc else imports
    path.write_text(f"{whole}\n\n\n{body}\n", encoding="utf-8")
    subprocess.run(["git", "add", "-N", str(path)], check=True)


def _with_imports(text: str, imports: str) -> str:
    """Return *text* with *imports* after its docstring and before its own."""
    body = ast.parse(text).body
    after = (body[0].end_lineno or 0) if body and _is_docstring(body[0]) else 0
    lines = text.splitlines()
    return "\n".join([*lines[:after], "", imports, *lines[after:]]) + "\n"


def main(arguments: list[str]) -> None:
    """Run the subcommand *arguments* name."""
    match arguments:
        case ["move", *pairs] if pairs and len(pairs) % 2 == 0:
            move_modules(dict(zip(pairs[::2], pairs[1::2], strict=True)))
        case ["extract", source, target, doc, *names] if names:
            extract(source, target, doc, frozenset(names))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
