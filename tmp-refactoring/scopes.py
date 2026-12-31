"""
Register each scope's commands in one module of `iglootools.cli`, not by decorator.

    uv run --no-sync python tmp-refactoring/scopes.py

`iglootools.cli` becomes a package: `root`, and one module per scope whose commands come
from several domains. Each takes the arguments of the decorators it replaces, in the
order `--help` lists the commands, which leaves the commands plain functions that know
no scope and can move to their domain.
"""

import ast
import re
import subprocess
from pathlib import Path

SOURCE = Path("src/iglootools")
CLI = SOURCE / "cli"


def main() -> None:
    """Turn the root app into a package, then write its three scopes."""
    held = SOURCE / "cli_held.py"
    _git("mv", str(CLI.with_suffix(".py")), str(held))
    CLI.mkdir(exist_ok=True)
    _git("mv", str(held), str(CLI / "root.py"))
    (CLI / "__init__.py").write_text(
        '"""\n'
        "The `iglootools` command: its root, and the scopes made of several domains'.\n"
        "\n"
        "A command is a plain function in its domain's `cli`. The scope's module here\n"
        "registers it, with its name, its place in `--help` and the rules it cites.\n"
        '"""\n\n'
        "from iglootools.cli.root import app, main\n\n"
        '__all__ = ["app", "main"]\n',
        encoding="utf-8",
    )
    for scope in ("repo", "workspace"):
        package = SOURCE / scope / "cli"
        _write_scope(scope, package, _registered(package / "__init__.py"))
        for name in ("app", "composed"):
            (package / f"{name}.py").unlink(missing_ok=True)
        (package / "__init__.py").write_text(
            f'"""The commands of `iglootools {scope}`."""\n',
            encoding="utf-8",
        )
    _write_python()
    root = CLI / "root.py"
    text = root.read_text(encoding="utf-8")
    for scope in ("python", "repo", "workspace"):
        text = text.replace(
            f"from iglootools.{scope} import cli as {scope}_cli\n",
            f"from iglootools.cli import {scope}\n",
        ).replace(f"{scope}_cli.app", f"{scope}.app")
    root.write_text(text, encoding="utf-8")
    _git("add", "-A", "src")
    fix = ["ruff", "check", "--quiet", "--fix", "--select", "F401,I001,COM812"]
    form = ["ruff", "format", "--quiet"]
    for command in (fix, form, fix, form):
        subprocess.run([*command, "src", "tests"], check=True)


def _git(*arguments: str) -> None:
    subprocess.run(["git", *arguments], check=True)


def _registered(init: Path) -> list[Path]:
    """Return the command modules *init* imports, in the order it lists them."""
    return [
        init.parent / f"{alias.name}.py"
        for node in ast.parse(init.read_text(encoding="utf-8")).body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name != "app"
    ]


def _write_scope(scope: str, package: Path, modules: list[Path]) -> None:
    doc = ast.get_docstring(
        ast.parse((package / "__init__.py").read_text(encoding="utf-8")),
        clean=False,
    )
    app = ast.parse((package / "app.py").read_text(encoding="utf-8")).body[-1]
    dotted = f"iglootools.{scope}.cli"
    imported = ", ".join(m.stem for m in modules if m.stem != "composed")
    parts = [_register(module, module.stem) for module in modules]
    (CLI / f"{scope}.py").write_text(
        "\n".join(
            [
                f'"""{doc}"""\n',
                *(line for imports, _ in parts for line in imports),
                f"from {dotted} import {imported}",
                "import typer\n",
                f"{ast.unparse(app)}\n",
                *(line for _, commands in parts for line in commands),
            ],
        ),
        encoding="utf-8",
    )


def _write_python() -> None:
    module = SOURCE / "python" / "cli.py"
    imports, commands = _register(module, "python_cli")
    text = module.read_text(encoding="utf-8")
    start = text.index("app = typer.Typer(")
    end = text.index("\n)\n", start) + 3
    (CLI / "python.py").write_text(
        "\n".join(
            [
                '"""The `iglootools python` commands: build, reinstall, versions."""\n',
                *imports,
                "from iglootools.python import cli as python_cli",
                "import typer\n",
                text[start:end],
                *commands,
            ],
        ),
        encoding="utf-8",
    )
    module.write_text(text[:start] + text[end:], encoding="utf-8")


def _register(module: Path, name: str) -> tuple[list[str], list[str]]:
    """Take the decorators off *module*, and return its imports and their calls."""
    text = module.read_text(encoding="utf-8")
    tree = ast.parse(text)
    imports = [
        ast.unparse(node) for node in tree.body if isinstance(node, ast.ImportFrom)
    ]
    imports = [line for line in imports if ".cli.app import" not in line]
    commands: list[str] = []
    lines = text.splitlines(keepends=True)
    defined = {
        found.id
        for node in tree.body
        if isinstance(node, ast.Assign)
        for found in node.targets
        if isinstance(found, ast.Name)
    } | {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    for node in tree.body:
        said = ast.get_source_segment(text, node) or ""
        if isinstance(node, ast.Expr | ast.For) and "app.command(" in said:
            commands.append(_qualified(said, defined, name) if defined else said)
            first, last = node.lineno, node.end_lineno or 0
            lines[first - 1 : last] = [""] * (last - first + 1)
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            call = ast.get_source_segment(text, decorator) or ""
            if not call.startswith("app.command("):
                continue
            commands.append(f"{call}({name}.{node.name})")
            first, last = decorator.lineno, decorator.end_lineno or 0
            lines[first - 1 : last] = [""] * (last - first + 1)
    module.write_text(
        "".join(line for line in lines if ".cli.app import app" not in line),
        encoding="utf-8",
    )
    return imports, commands


def _qualified(text: str, defined: set[str], module: str) -> str:
    """Return *text* reading each name in *defined* from *module*."""
    names = "|".join(sorted(defined))
    return re.sub(rf"(?<![\w.])({names})(?!\w)", rf"{module}.\1", text)


if __name__ == "__main__":
    main()
