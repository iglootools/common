"""Put the families together: every check that applies to a project."""

import shlex
from collections import Counter
from dataclasses import replace

from iglootools.projectfacts.declared import CHECK_FAMILIES
from iglootools.projectfacts.owncommands import argv_of
from iglootools.projectfacts.settings import OwnCommand
from iglootools.standards.checks.model import (
    Check,
    Context,
    Family,
    Files,
    Kind,
)
from iglootools.standards.checks.registry.declare import (
    LOCKING,
    command_check,
    iglootools_check,
)
from iglootools.standards.checks.registry.fmt import fmt_checks
from iglootools.standards.checks.registry.generators import generators_of
from iglootools.standards.checks.registry.lint import lint_checks
from iglootools.standards.checks.registry.locks import locks_of
from iglootools.standards.checks.registry.suites import runtime_of, suite_check, suites
from iglootools.standards.checks.ruletable import rules_of


def built_in(context: Context) -> list[Check]:
    """Return iglootools' checks that apply to the project, in the order they run."""
    return [
        replace(check, rules=rules_of(check))
        for check in (
            *lint_checks(context),
            *fmt_checks(context),
            *_gen_checks(context),
            *_lock_checks(context),
            *_test_checks(context),
        )
    ]


def _gen_checks(context: Context) -> list[Check]:
    return [
        iglootools_check(Family.GEN, name, f"Regenerate {what}", *args, files=files)
        for name, what, args, files in generators_of(context)
    ]


def _lock_checks(context: Context) -> list[Check]:
    return [
        iglootools_check(
            Family.LOCK,
            name,
            f"Regenerate {lockfile} from {manifest}",
            "repo",
            "project",
            f"lock-{name}",
            needs=LOCKING,
            files=Files((lockfile, manifest)),
        )
        for name, lockfile, manifest in locks_of(context)
    ]


def _test_checks(context: Context) -> list[Check]:
    runtime = runtime_of(context)
    return [
        *(suite_check(suite, runtime) for suite in suites(context)),
        *(
            [
                command_check(
                    Family.TEST,
                    "pnpm",
                    "Run the package.json test script",
                    "pnpm",
                    "test",
                ),
            ]
            if "test" in context.scripts
            else []
        ),
    ]


def own(context: Context) -> list[Check]:
    """
    Return the project's own commands, as checks of the families they extend.

    A command of `gen` takes `--check`, as iglootools' own generators do, so it is also
    the lint of the same name, which fails when what it writes is out of date.
    """
    return [
        check
        for command in context.settings.commands_of(*CHECK_FAMILIES)
        for check in _own_checks(command)
    ]


def _own_checks(command: OwnCommand) -> list[Check]:
    family = Family.TEST if command.family == "test-quick" else Family(command.family)
    argv = argv_of(command)
    check = Check(
        family,
        command.name,
        command.description,
        Kind.COMMAND,
        argv,
        quick=command.family != "test",
        own=True,
    )
    if family != Family.GEN:
        return [check]
    return [
        check,
        Check(
            Family.LINT,
            command.name,
            f"Check that `{shlex.join(command.argv)}` changes nothing",
            Kind.COMMAND,
            (*argv, "--check"),
            fix=(Family.GEN, command.name),
            own=True,
        ),
    ]


class TakenNameError(ValueError):
    """An own command has the name of another check of its family."""

    def __init__(self, check: Check) -> None:
        """Build the error from the check of the own command."""
        super().__init__(f"{check.family}.{check.name} is already the name of a check")
        self.check = check


def available(context: Context) -> list[Check]:
    """
    Return every check of the project: iglootools', then the project's own.

    Raises TakenNameError for an own command that could not be told from another.
    """
    checks = [*built_in(context), *own(context)]
    counts = Counter((check.family, check.name) for check in checks)
    for check in checks:
        if check.own and counts[check.family, check.name] > 1:
            raise TakenNameError(check)
    return checks
