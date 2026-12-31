"""The wording of what `clean` finds, for the CLI to print."""

from collections.abc import Sequence
from pathlib import Path

from iglootools.foundation.sizes import format_size
from iglootools.project.clean.leftovers import Leftover, LeftoverKind, total_size

_LABELS = {
    LeftoverKind.BUILD_ARTIFACT: "build artifacts",
    LeftoverKind.TOOL_CACHE: "caches of the tools",
    LeftoverKind.BYTECODE: "Python bytecode",
    LeftoverKind.EMPTIED_DIRECTORY: "directories left with only bytecode",
}


def format_leftovers(root: Path, leftovers: Sequence[Leftover]) -> list[str]:
    """Return a line per kind of leftover in the checkout at *root*, with its size."""
    by_kind = {
        kind: [leftover for leftover in leftovers if leftover.kind == kind]
        for kind in LeftoverKind
    }
    return [
        f"{format_size(total_size(found)):>8}  {_LABELS[kind]}: {_names(root, found)}"
        for kind, found in by_kind.items()
        if found
    ]


def _names(root: Path, found: Sequence[Leftover]) -> str:
    # Dozens of paths that all end in __pycache__ would hide the rest.
    if found[0].kind == LeftoverKind.BYTECODE:
        return f"{len(found)} in all"
    else:
        return ", ".join(str(leftover.path.relative_to(root)) for leftover in found)
