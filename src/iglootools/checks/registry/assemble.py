"""Put the families together: every check that applies to a project."""

from dataclasses import replace

from iglootools.checks.model import (
    Check,
    Context,
    Family,
    Files,
    Kind,
)
from iglootools.checks.registry.declare import (
    LOCKING,
    command_check,
    iglootools_check,
)
from iglootools.checks.registry.fmt import fmt_checks
from iglootools.checks.registry.generators import generators_of
from iglootools.checks.registry.lint import lint_checks
from iglootools.checks.registry.locks import locks_of
from iglootools.checks.registry.suites import runtime_of, suite_check, suites
from iglootools.checks.ruletable import rules_of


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
    """Return the project's own mise tasks, as checks of the families they extend."""
    return [
        _own_check(key, task) for key, tasks in context.settings.tasks for task in tasks
    ]


def _own_check(key: str, task: str) -> Check:
    family = Family.TEST if key == "test-quick" else Family(key)
    return Check(
        family,
        task.removeprefix(f"{family}-"),
        f"Run the project's own mise task {task}",
        Kind.MISE_TASK,
        (task,),
        quick=key != "test",
        own=True,
    )


def available(context: Context) -> list[Check]:
    """Return every check of the project: iglootools', then the project's own."""
    return [*built_in(context), *own(context)]
