"""What a published package may import: only what installing it brings."""

import ast
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from iglootools.foundation.distributions import third_party_imports


@dataclass(frozen=True)
class PublishedPackage:
    """The package a project publishes, and the top-level modules it may import."""

    directory: Path
    """Relative to the project's root."""
    importable: frozenset[str]


def published_package(
    package: str,
    requirements: Sequence[str],
    *,
    in_src: bool,
    distributions: Mapping[str, list[str]] | None = None,
) -> PublishedPackage:
    """
    Return *package*, which may import itself, Python's library and *requirements*.

    *in_src* says whether it is under `src/`. *distributions* is third_party_imports':
    the running environment's by default, which has to be the project's.
    """
    return PublishedPackage(
        Path("src") / package if in_src else Path(package),
        frozenset(
            {
                package,
                *sys.stdlib_module_names,
                *third_party_imports(requirements, distributions),
            },
        ),
    )


def undeclared_imports(
    path: Path,
    tree: ast.AST,
    published: PublishedPackage,
) -> Iterator[tuple[int, str]]:
    """
    Yield the line and top-level module of each import *published* does not declare.

    Nothing for a *path* outside the package, such as a test. What is imported for the
    type checker alone, under `if TYPE_CHECKING`, never runs, so it is left out.
    """
    if path.is_relative_to(published.directory):
        for line, module in _imports(tree):
            top = module.partition(".")[0]
            if top not in published.importable:
                yield line, top


def _imports(node: ast.AST) -> Iterator[tuple[int, str]]:
    match node:
        case ast.Import(names=names, lineno=line):
            yield from ((line, alias.name) for alias in names)
        case ast.ImportFrom(module=str(module), level=0, lineno=line):
            yield line, module
        case ast.If(
            test=ast.Name(id="TYPE_CHECKING") | ast.Attribute(attr="TYPE_CHECKING"),
            orelse=orelse,
        ):
            for child in orelse:
                yield from _imports(child)
        case _:
            for child in ast.iter_child_nodes(node):
                yield from _imports(child)
