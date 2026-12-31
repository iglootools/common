"""
Move the modules of one area to their place in the layout by domain, as STEPS says.

    uv run --no-sync python tmp-refactoring/layout.py NAME

Each step moves modules and packages, extracts names from some, words the docstring of
each package it creates, removes the packages it empties, and tidies the imports.
"""

import ast
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from restructure import extract, module_path, move_modules

WIDTH = 88
MODULE = re.compile(r"iglootools\.\w+\.|tests/\w+/")


@dataclass(frozen=True)
class Part:
    """Names to extract: their module, the one they go to, and its docstring."""

    source: str
    target: str
    names: str
    doc: str = ""


@dataclass(frozen=True)
class Step:
    """
    What moves for one area.

    *moves* and *tests* have one `old new` pair per line, without the `iglootools.` and
    `tests.` they all start with; an empty line ends a batch, made before the next.
    *docs* are the docstrings of packages, by name; *emptied* the packages and modules
    it deletes; *aliases* the names imports give modules, renamed; and *replaced* what
    the rewriting leaves badly said: a file, its text, and the text instead.
    """

    moves: str = ""
    parts: tuple[Part, ...] = ()
    tests: str = ""
    docs: dict[str, str] = field(default_factory=dict[str, str])
    emptied: str = ""
    aliases: dict[str, str] = field(default_factory=dict[str, str])
    replaced: tuple[tuple[str, str, str], ...] = ()


STEPS = {
    "run": Step(
        moves="""
project.cli.workspace.run_cmd checkouts.cli.workspace.run_cmd
project.run checkouts.run
""",
        parts=(Part("project.output", "checkouts.output", "format_run_reason"),),
        tests="""
project.test_output checkouts.test_run_output
project.test_run checkouts.test_run
""",
        aliases={"project_output": "checkouts_output"},
        emptied="src/iglootools/project/output.py src/iglootools/project/cli/workspace",
    ),
    "repo": Step(
        moves="""
workspace.clone repo.clone
workspace.cliwiring.repository repo.cliwiring
""",
        parts=(
            Part(
                "repo.clone",
                "workspace.repositories",
                "checkout_path existing_origins",
                "Find where the workspace's repositories are checked out.",
            ),
        ),
        tests="workspace.test_clone repo.test_clone",
        docs={
            "repo": "One repository checked out on this computer.",
            "workspace": "The directory the iglootools repositories are cloned into.",
            "workspace.cliwiring": "What the commands on every repository start from.",
        },
    ),
}


def main(name: str) -> None:
    """Make the step called *name*."""
    step = STEPS[name]
    _move("iglootools", step.moves)
    for part in step.parts:
        extract(
            f"iglootools.{part.source}",
            f"iglootools.{part.target}",
            part.doc,
            frozenset(part.names.split()),
        )
    _move("tests", step.tests)
    for package, doc in step.docs.items():
        init = module_path(f"iglootools.{package}")
        init.write_text(f'"""{doc}"""\n', encoding="utf-8")
    for package in step.emptied.split():
        path = Path(package)
        left = [
            f
            for f in ([path] if path.suffix else path.rglob("*.py"))
            if any(
                isinstance(node, ast.FunctionDef | ast.ClassDef | ast.Assign)
                for node in ast.parse(f.read_text(encoding="utf-8")).body
            )
        ]
        if left:
            said = f"{package} still holds {left}"
            raise SystemExit(said)
        subprocess.run(["git", "rm", "-rqf", package], check=True)
    _rename_aliases(step.aliases)
    for file, old, new in step.replaced:
        found = Path(file).read_text(encoding="utf-8")
        if old not in found:
            said = f"{old!r} is not in {file}"
            raise SystemExit(said)
        Path(file).write_text(found.replace(old, new), encoding="utf-8")
    fix = ["ruff", "check", "--quiet", "--fix", "--select", "F401,I001,COM812"]
    form = ["ruff", "format", "--quiet"]
    # Twice: formatting wraps lines, which then lack their trailing comma.
    for command in (fix, form, fix, form):
        subprocess.run([*command, "src", "tests"], check=True)
    for path in _python_files():
        _wrap_prose(path)
    subprocess.run(["rumdl", "fmt", "--quiet", "."], check=True)


def _python_files() -> list[Path]:
    return [path for root in ("src", "tests") for path in Path(root).rglob("*.py")]


def _rename_aliases(aliases: dict[str, str]) -> None:
    for path in _python_files() if aliases else []:
        text = path.read_text(encoding="utf-8")
        for old, new in aliases.items():
            text = re.sub(rf"(?<![\w.]){old}(?!\w)", new, text)
            text = text.replace(f"import {new} as {new}", f"import {new}")
            text = text.replace(f", {new} as {new}", f", {new}")
        path.write_text(text, encoding="utf-8")


def _wrap_prose(path: Path) -> None:
    """Wrap again each paragraph where a module's new name made a line too long."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    prose = _prose_lines(text)
    long = next(
        (n for n in sorted(prose) if len(lines[n]) > WIDTH and MODULE.search(lines[n])),
        None,
    )
    if long is None:
        return
    found = re.match(r"\s*(?:# )?", lines[long])
    prefix = found[0] if found else ""

    def belongs(n: int) -> bool:
        said = lines[n].removeprefix(prefix) if n in prose else ""
        return lines[n].startswith(prefix) and bool(said) and not said[0].isspace()

    first, last = long, long
    while belongs(first - 1):
        first -= 1
    while belongs(last + 1):
        last += 1
    said = " ".join(line.removeprefix(prefix) for line in lines[first : last + 1])
    lines[first : last + 1] = textwrap.wrap(
        said,
        WIDTH,
        initial_indent=prefix,
        subsequent_indent=prefix,
        break_long_words=False,
        break_on_hyphens=False,
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _wrap_prose(path)


def _prose_lines(text: str) -> set[int]:
    """Return the lines, from 0, of the comments and inside the docstrings."""
    return {
        line
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for line in range(node.lineno, (node.end_lineno or 0) - 1)
    } | {n for n, line in enumerate(text.splitlines()) if re.match(r"\s*# ", line)}


def _move(root: str, pairs: str) -> None:
    for batch in filter(None, pairs.strip().split("\n\n")):
        names = [line.split() for line in batch.splitlines()]
        move_modules({f"{root}.{old}": f"{root}.{new}" for old, new in names})


if __name__ == "__main__":
    main(sys.argv[1])
