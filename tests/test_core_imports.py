"""
Importing core code loads neither Rich nor Typer.

The packages are grouped by domain, not by layer: a group's CLI is its `cli`, what other
groups' commands use of its CLI its `cliwiring` module, and its wording its `output`
module; what every command shares is the top-level `cliwiring` package. Everything else
is core, and core code never imports presentation. The import-linter contracts in
pyproject.toml forbid that edge, but they skip a module that is both a source and a
target, so this asserts the outcome too.

Each group is checked in a fresh interpreter, since the test process itself has long
since imported everything.
"""

import importlib
import json
import pkgutil
import subprocess
import sys

import pytest

import iglootools

PRESENTATION_MODULES = ["rich", "typer"]

NON_CORE_MODULES = {"api", "cli", "cliwiring"}
"""Top-level modules that are presentation, not core."""

NON_CORE_PARTS = {"cli", "cliwiring", "output"}
"""Modules of a group that are presentation, not core."""

CORE_GROUPS = sorted(
    m.name
    for m in pkgutil.iter_modules(iglootools.__path__)
    if m.name not in NON_CORE_MODULES
)


def _core_modules(group: str) -> list[str]:
    root = importlib.import_module(f"iglootools.{group}")
    submodules = (
        m.name
        for m in pkgutil.walk_packages(
            getattr(root, "__path__", []),
            f"{root.__name__}.",
        )
    )
    return [
        root.__name__,
        *sorted(
            name for name in submodules if NON_CORE_PARTS.isdisjoint(name.split("."))
        ),
    ]


def _loaded_after_import(modules: list[str]) -> list[str]:
    code = (
        "import importlib, json, sys\n"
        f"for m in {modules!r}: importlib.import_module(m)\n"
        f"print(json.dumps([m for m in {PRESENTATION_MODULES!r}"
        " if m in sys.modules]))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    return [str(module) for module in json.loads(result.stdout)]


@pytest.mark.parametrize("group", CORE_GROUPS)
def test_core_code_does_not_load_presentation(group: str) -> None:
    assert _loaded_after_import(_core_modules(group)) == []


def test_core_modules_are_discovered() -> None:
    assert {"common", "project", "services", "standards"} <= set(CORE_GROUPS)
    assert "iglootools.pullrequests.merge" in _core_modules("pullrequests")
    standards = _core_modules("standards")
    assert "iglootools.standards.githubsettings.output" not in standards
    common = _core_modules("common")
    assert "iglootools.common.guidelines.cli.rule_tables_cmd" not in common
