"""
Every package src/ imports is the standard library's, iglootools' or a declared one.

A package only a dev dependency or another dependency installs is there in common's
own environment and missing from a project's, where the command then fails to start.
"""

import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]
IMPORT_NAMES = {"mermaid-ascii-diagrams": "mermaid_ascii"}
"""Distributions imported under another name than their own."""


def _declared() -> set[str]:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    names = {
        re.split(r"[<>=!~\[; ]", requirement, maxsplit=1)[0]
        for requirement in pyproject["project"]["dependencies"]
    }
    return {IMPORT_NAMES.get(name, name.replace("-", "_")) for name in names}


def _imported() -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module is not None
            ):
                modules = [node.module]
            else:
                continue
            for module in modules:
                found.setdefault(module.split(".")[0], path)
    return found


def test_src_imports_only_declared_packages() -> None:
    allowed = {*sys.stdlib_module_names, "iglootools", *_declared()}
    undeclared = {
        name: str(path.relative_to(ROOT))
        for name, path in _imported().items()
        if name not in allowed
    }
    assert undeclared == {}
