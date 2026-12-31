"""Read what git says of a project's files, for the setup rules and their fixes."""

from collections.abc import Mapping
from pathlib import Path

from iglootools.foundation.process import Run, capture
from iglootools.standards.setup.model import EXECUTABLE_MODE
from iglootools.standards.setup.reading import ProjectSource
from iglootools.tools.git.local import git


def read_source(
    root: Path,
    texts: Mapping[Path, str] | None = None,
    *,
    run: Run = capture,
) -> ProjectSource:
    """
    Return the project at *root*, with *texts*, by relative path, not written yet.

    Raises GitStepError when git cannot list the files.
    """
    staged = [
        line.split(maxsplit=3)
        for line in git(root, "ls-files", "-s", run=run).splitlines()
    ]
    return ProjectSource(
        root,
        frozenset(path for *_, path in staged),
        frozenset(path for mode, *_, path in staged if mode == EXECUTABLE_MODE),
        texts or {},
    )
