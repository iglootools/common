"""
Move an iglootools module to another package, and rewrite every reference to it.

Usage, from the repository's root:

    uv run --no-sync python tmp-refactoring/move_module.py \
        iglootools.common.pins iglootools.pins

The module keeps its name, so the code that uses it changes only in its imports. It
moves the module and its test file (tests/<package>/test_<name>.py) with git mv,
rewrites the imports of it under src/ and tests/, and replaces its dotted name and
its paths in every tracked text file. The destination package must already exist.
Run `mise run fmt` afterwards: it sorts the imports this leaves out of order.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

TEXT_SUFFIXES = {".py", ".md", ".toml", ".json", ".yml", ".yaml", ".txt", ".sh"}


def main(old: str, new: str) -> None:
    """Move the module *old* to *new*, its test with it, and rewrite references."""
    old_parent, _, name = old.rpartition(".")
    new_parent, _, new_name = new.rpartition(".")
    if name != new_name:
        sys.exit(f"{old} and {new} must have the same name.")
    if not _source(new_parent).is_dir() and new_parent != "iglootools":
        sys.exit(f"Create the package {new_parent} first.")
    _git("mv", str(_module_path(old)), str(_module_path(new)))
    old_test, new_test = _test_path(old), _test_path(new)
    if old_test.exists():
        new_test.parent.mkdir(parents=True, exist_ok=True)
        init = new_test.parent / "__init__.py"
        if not init.exists():
            init.write_text("")
            _git("add", str(init))
        _git("mv", str(old_test), str(new_test))
    for path in _tracked():
        text = path.read_text(encoding="utf-8")
        changed = _replace_names(text, old, new)
        if path.suffix == ".py":
            changed = _rewrite_imports(changed, old_parent, new_parent, name)
        if changed != text:
            path.write_text(changed, encoding="utf-8")


def _source(dotted: str) -> Path:
    return Path("src", *dotted.split("."))


def _module_path(dotted: str) -> Path:
    return _source(dotted).with_suffix(".py")


def _test_path(dotted: str) -> Path:
    parts = dotted.split(".")[1:]
    return Path("tests", *parts[:-1], f"test_{parts[-1]}.py")


def _tracked() -> list[Path]:
    listed = _git("ls-files").splitlines()
    return [
        Path(line)
        for line in listed
        if Path(line).suffix in TEXT_SUFFIXES
        and not line.startswith("tmp-refactoring/")
        and Path(line).is_file()
    ]


def _replace_names(text: str, old: str, new: str) -> str:
    """Replace the dotted name, and the module's and its test's paths."""
    replacements = [
        (old, new),
        (_module_path(old).as_posix(), _module_path(new).as_posix()),
        (_test_path(old).as_posix(), _test_path(new).as_posix()),
    ]
    for before, after in replacements:
        text = re.sub(rf"(?<![\w.]){re.escape(before)}(?![\w])", after, text)
    return text


def _rewrite_imports(text: str, old_parent: str, new_parent: str, name: str) -> str:
    """Rewrite `from <old_parent> import <name>`, which binds the module by name."""
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    statements = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == old_parent
        and any(alias.name == name for alias in node.names)
    ]
    for node in sorted(statements, key=lambda node: node.lineno, reverse=True):
        start, end = node.lineno - 1, node.end_lineno or node.lineno
        indent = lines[start][: len(lines[start]) - len(lines[start].lstrip())]
        moved = [alias for alias in node.names if alias.name == name]
        kept = [alias for alias in node.names if alias.name != name]
        rewritten = [
            *([_from(indent, old_parent, kept)] if kept else []),
            _from(indent, new_parent, moved),
        ]
        lines[start:end] = rewritten
    return "".join(lines)


def _from(indent: str, module: str, names: list[ast.alias]) -> str:
    listed = ", ".join(
        alias.name if alias.asname is None else f"{alias.name} as {alias.asname}"
        for alias in names
    )
    return f"{indent}from {module} import {listed}\n"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


if __name__ == "__main__":
    main(*sys.argv[1:])
