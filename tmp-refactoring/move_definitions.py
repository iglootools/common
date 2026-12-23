"""
Move top-level definitions from one module to another, and rewrite their callers.

Usage, from the repository's root:

    uv run --no-sync python tmp-refactoring/move_definitions.py \
        src/iglootools/common/output.py src/iglootools/adoption/output.py \
        --doc "The wording of adopting a release." --alias adoption_output \
        format_adopt_event format_adopt_outcome

Each name is a function, a class or an assigned constant (with the docstring that
follows it, and the comments and decorators above it). A destination that does not exist
yet is created with the *--doc* docstring (none for a test module) and every import of
the source, the unused ones left for `ruff check --fix` to drop. Every module under src/
and tests/ that reaches a moved name through the source module
(`output.format_adopt_event`, or `from ...output import format_adopt_event`) reaches it
through the destination instead, imported as *--alias*. Refuses when the definitions
left behind use a moved one (unless --source-imports, which imports them into the source
from the destination), or a moved one uses one left behind. Run `mise run fmt`
afterwards.
"""

import argparse
import ast
import re
import sys
from pathlib import Path


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--doc", default="")
    parser.add_argument("--alias", default="")
    parser.add_argument("--source-imports", action="store_true")
    parser.add_argument("names", nargs="+")
    return parser.parse_args()


def main() -> None:
    """Move the definitions the command line names, and rewrite their callers."""
    args = _arguments()
    moved = set(args.names)
    text = args.source.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    spans = _spans(tree, lines, moved)
    missing = moved - {name for name, _ in spans}
    if missing:
        sys.exit(f"Not defined at the top of {args.source}: {sorted(missing)}")
    taken = {line for _, (start, end) in spans for line in range(start, end)}
    kept_text = "".join(line for at, line in enumerate(lines) if at not in taken)
    moved_text = "\n".join(
        "".join(lines[start:end])
        for _, (start, end) in sorted(spans, key=lambda span: span[1])
    )
    still_used = _used(kept_text) & moved
    if still_used and args.source_imports:
        kept_text = _import_into(kept_text, _dotted(args.destination), still_used)
        still_used = set()
    _refuse_crossing(still_used, moved_text, _defined(tree) - moved)
    args.source.write_text(kept_text, encoding="utf-8")
    _write_destination(args.destination, args.doc, _imports(tree, lines), moved_text)
    _rewrite_callers(args.source, args.destination, moved, args.alias)


def _rewrite_callers(
    source: Path,
    destination: Path,
    moved: set[str],
    alias: str,
) -> None:
    source_module = _dotted(source)
    destination_module = _dotted(destination)
    for path in sorted([*Path("src").rglob("*.py"), *Path("tests").rglob("*.py")]):
        if path in (source, destination):
            continue
        before = path.read_text(encoding="utf-8")
        after = _rewrite_caller(
            before,
            source_module,
            destination_module,
            moved,
            alias or destination_module.rpartition(".")[2],
        )
        if after != before:
            path.write_text(after, encoding="utf-8")


def _spans(
    tree: ast.Module,
    lines: list[str],
    moved: set[str],
) -> list[tuple[str, tuple[int, int]]]:
    """Return each moved definition's name and the lines it takes, 0-based, end out."""
    body = tree.body
    found = []
    for at, node in enumerate(body):
        name = _name(node)
        if name not in moved:
            continue
        start = min(
            [node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))],
        )
        start -= 1
        while start > 0 and lines[start - 1].lstrip().startswith("#"):
            start -= 1
        end = node.end_lineno or node.lineno
        following = body[at + 1] if at + 1 < len(body) else None
        if (
            isinstance(node, ast.Assign | ast.AnnAssign)
            and isinstance(following, ast.Expr)
            and isinstance(following.value, ast.Constant)
            and isinstance(following.value.value, str)
        ):
            end = following.end_lineno or end
        found.append((name, (start, end)))
    return found


def _name(node: ast.stmt) -> str | None:
    match node:
        case ast.FunctionDef(name=name) | ast.ClassDef(name=name):
            return name
        case ast.Assign(targets=[ast.Name(id=name)]):
            return name
        case ast.AnnAssign(target=ast.Name(id=name)):
            return name
        case ast.TypeAlias(name=ast.Name(id=name)):
            return name
        case _:
            return None


def _defined(tree: ast.Module) -> set[str]:
    return {name for node in tree.body if (name := _name(node)) is not None}


def _used(text: str) -> set[str]:
    return {node.id for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Name)}


def _import_into(text: str, module: str, names: set[str]) -> str:
    """Import *names* from *module* into *text*, before its first import."""
    tree = ast.parse(text)
    first_import = min(
        node.lineno
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
    )
    lines = text.splitlines(keepends=True)
    lines.insert(first_import - 1, f"from {module} import {', '.join(sorted(names))}\n")
    return "".join(lines)


def _refuse_crossing(still_used: set[str], moved_text: str, kept: set[str]) -> None:
    if still_used:
        sys.exit(f"What stays uses what moves: {sorted(still_used)}")
    left_behind = _used(moved_text) & kept
    if left_behind:
        sys.exit(f"What moves uses what stays: {sorted(left_behind)}")


def _imports(tree: ast.Module, lines: list[str]) -> str:
    return "".join(
        "".join(lines[node.lineno - 1 : node.end_lineno])
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
    )


def _write_destination(path: Path, doc: str, imports: str, moved_text: str) -> None:
    if path.exists():
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        last_import = max(
            (
                node.end_lineno or node.lineno
                for node in tree.body
                if isinstance(node, ast.Import | ast.ImportFrom)
            ),
            default=1,
        )
        lines = text.splitlines(keepends=True)
        merged = [*lines[:last_import], imports, *lines[last_import:]]
        path.write_text(
            "".join(merged).rstrip("\n") + "\n\n\n" + moved_text,
            encoding="utf-8",
        )
        return
    if not doc and path.parts[0] != "tests":
        sys.exit(f"Give --doc: {path} does not exist yet.")
    header = f'"""{doc}"""\n\n' if doc else ""
    path.write_text(f"{header}{imports}\n\n{moved_text}", encoding="utf-8")


def _dotted(path: Path) -> str:
    return ".".join(path.with_suffix("").parts[1:])


def _rewrite_caller(
    text: str,
    source_module: str,
    destination_module: str,
    moved: set[str],
    alias: str,
) -> str:
    """Point *text*'s uses of the moved names at the destination module."""
    tree = ast.parse(text)
    source_parent, _, source_name = source_module.rpartition(".")
    destination_parent, _, destination_name = destination_module.rpartition(".")
    bound = {
        item.asname or item.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == source_parent
        for item in node.names
        if item.name == source_name
    }
    lines = text.splitlines(keepends=True)
    direct = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == source_module
        and any(item.name in moved for item in node.names)
    ]
    for node in sorted(direct, key=lambda node: node.lineno, reverse=True):
        start, end = node.lineno - 1, node.end_lineno or node.lineno
        indent = lines[start][: len(lines[start]) - len(lines[start].lstrip())]
        kept = [item for item in node.names if item.name not in moved]
        taken = [item for item in node.names if item.name in moved]
        lines[start:end] = [
            *([_from(indent, source_module, kept)] if kept else []),
            _from(indent, destination_module, taken),
        ]
    text = "".join(lines)
    uses = [
        (name, attribute)
        for name in bound
        for attribute in moved
        if re.search(rf"(?<![\w.]){re.escape(name)}\.{attribute}\b", text)
    ]
    if not uses:
        return text
    for name, attribute in uses:
        text = re.sub(
            rf"(?<![\w.]){re.escape(name)}\.{attribute}\b",
            f"{alias}.{attribute}",
            text,
        )
    binding = (
        destination_name
        if alias == destination_name
        else f"{destination_name} as {alias}"
    )
    first_import = min(
        node.lineno
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
    )
    lines = text.splitlines(keepends=True)
    lines.insert(first_import - 1, f"from {destination_parent} import {binding}\n")
    return "".join(lines)


def _from(indent: str, module: str, names: list[ast.alias]) -> str:
    listed = ", ".join(
        item.name if item.asname is None else f"{item.name} as {item.asname}"
        for item in names
    )
    return f"{indent}from {module} import {listed}\n"


if __name__ == "__main__":
    main()
