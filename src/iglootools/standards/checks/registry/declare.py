"""Declare a check: how it runs, and the kinds of files most of them read."""

from iglootools.preflight import requirements
from iglootools.preflight.requirements import Requirement
from iglootools.standards.checks.model import (
    TOOLCHAIN,
    Check,
    Family,
    Files,
    Finder,
    Kind,
)

LOCKING = (requirements.GIT, requirements.MISE)
"""What regenerating a lock needs: not the dependencies, which it is how to fix."""

PYTHON_FILES = Files(("**/*.py", "**/*.pyi"))
MARKDOWN = "**/*.md"
DPRINT_FILES = Files((), finder=Finder.DPRINT)
RUMDL_FILES = Files((MARKDOWN,), finder=Finder.RUMDL)


def iglootools_check(
    family: Family,
    name: str,
    description: str,
    *args: str,
    fix: tuple[Family, str] | None = None,
    needs: tuple[Requirement, ...] = TOOLCHAIN,
    files: Files | None = None,
) -> Check:
    """Return a check that runs the iglootools command *args* name."""
    return Check(
        family,
        name,
        description,
        Kind.IGLOOTOOLS,
        args,
        needs,
        fix,
        files=files,
    )


def command_check(
    family: Family,
    name: str,
    description: str,
    *argv: str,
    fix: tuple[Family, str] | None = None,
    files: Files | None = None,
) -> Check:
    """Return a check that runs the program *argv* name."""
    return Check(family, name, description, Kind.COMMAND, argv, fix=fix, files=files)
