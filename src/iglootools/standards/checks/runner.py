"""
Choosing the checks a command runs, what they need, and running each once.

A family command runs its members, or the ones named; preflight runs the lints and the
tests. Whatever the level, the checks are chosen first, their requirements gathered and
checked once, then each check runs once, in order, the rest still running after one
fails, so one run reports everything (mise.md › Run the checks through iglootools).
"""

import os
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from iglootools.preflight.requirements import Requirement
from iglootools.projectfacts.owncommands import located
from iglootools.standards.checks.model import Check, Family, groups

GUARD = "IGLOOTOOLS_CHECKS"
"""
Set for what a check runs, so an own command that runs a family command again,
which would run every check twice or forever, fails instead.
"""


class UnknownCheckError(ValueError):
    """A name that is neither a check of the family nor a group of them."""

    def __init__(self, family: Family, name: str, known: Sequence[str]) -> None:
        """Build the error from the family, the name and the names it knows."""
        super().__init__(f"no {family} check {name!r}")
        self.family = family
        self.name = name
        self.known = tuple(known)


def select(
    checks: Sequence[Check],
    family: Family,
    names: Sequence[str] = (),
    *,
    quick: bool = False,
) -> list[Check]:
    """
    Return the checks of *family* that *names* designate, all of them without names.

    A name is a check's own, or a group's: a prefix two or more checks share (`fmt`
    for `fmt-ruff` and `fmt-dprint`). With *quick*, only the quick tests. Raises
    UnknownCheckError for a name that is neither.
    """
    members = [
        check
        for check in checks
        if check.family == family and (check.quick or not quick)
    ]
    if not names:
        return members
    grouped = groups(list(checks), family)
    return list(
        dict.fromkeys(
            check
            for name in names
            for check in _designated(name, family, members, grouped)
        ),
    )


def _designated(
    name: str,
    family: Family,
    members: Sequence[Check],
    grouped: Mapping[str, Sequence[Check]],
) -> list[Check]:
    """Return the *members* that *name* designates; raises UnknownCheckError."""
    exact = [check for check in members if name in {check.name, check.task}]
    if exact:
        return exact
    if name in grouped:
        return [check for check in grouped[name] if check in members]
    known = {*(check.name for check in members), *grouped}
    raise UnknownCheckError(family, name, sorted(known))


def preflight(checks: Sequence[Check], *, quick: bool) -> list[Check]:
    """
    Return what preflight runs: every lint, then the tests, then the own commands.

    *quick* keeps the quick tests only, and leaves out the commands the project adds to
    the full preflight.
    """
    return [
        *select(checks, Family.LINT),
        *select(checks, Family.TEST, quick=quick),
        *([] if quick else select(checks, Family.PREFLIGHT)),
    ]


def needed(checks: Sequence[Check]) -> list[Requirement]:
    """Return what *checks* need, each requirement once, in the order first needed."""
    return list(dict.fromkeys(need for check in checks for need in check.needs))


@dataclass(frozen=True)
class Outcome:
    """How a check ended: its exit status, and how long it ran."""

    check: Check
    status: int
    seconds: float

    @property
    def ok(self) -> bool:
        """Whether the check passed."""
        return self.status == 0


type Execute = Callable[[Check], int]
type Notify = Callable[[Check], None]


def run_all(
    checks: Sequence[Check],
    execute: Execute,
    *,
    on_start: Notify,
    fail_fast: bool = False,
) -> list[Outcome]:
    """Run each of *checks* once, in order; with *fail_fast*, stop at a failure."""
    outcomes: list[Outcome] = []
    for check in checks:
        on_start(check)
        started = time.monotonic()
        status = execute(check)
        outcomes.append(Outcome(check, status, time.monotonic() - started))
        if status != 0 and fail_fast:
            break
    return outcomes


def command(
    check: Check,
    root: Path,
    *,
    which: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    """Return the argv that runs *check*, a program, where that program is found."""
    return located(check.argv, root, which=which)


def guarded(environ: Mapping[str, str]) -> dict[str, str]:
    """Return *environ* marked as running a check (GUARD)."""
    return {**environ, GUARD: "1"}


def nested(environ: Mapping[str, str]) -> bool:
    """Whether a check is already running: a family command started from a check."""
    return environ.get(GUARD) == "1"


def environment() -> dict[str, str]:
    """Return the process's environment, for what the checks run."""
    return dict(os.environ)
