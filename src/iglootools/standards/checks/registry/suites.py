"""The project's test suites, and the runtime each runs on."""

from collections.abc import Sequence

from iglootools.preflight import requirements
from iglootools.preflight.requirements import Requirement
from iglootools.projectfacts.owncommands import in_environment
from iglootools.projectfacts.settings import Runtime, Runtimes, Suite
from iglootools.standards.checks.model import TOOLCHAIN, Check, Context, Family, Kind

NEEDS = {"docker": requirements.DOCKER}
"""What a test suite or runtime can name in `needs`, beyond the toolchain."""


RUNTIME_OPTION = "--test-runtime"
"""
Selects the test runtime, by its name: of `repo checks test` and `preflight`, and of
pytest, where the project's conftest.py defines it.
"""


def suites(context: Context) -> tuple[Suite, ...]:
    """Return the pytest suites: the settings', else one running every test."""
    if not (context.is_python and context.has("tests/")):
        return ()
    return context.settings.suites or (
        Suite("pytest", (), (), "auto", quick=True, needs=()),
    )


def runtime_of(context: Context) -> Runtime | None:
    """
    Return the test runtime asked for, or the default; None if the project has none.

    Raises UnknownRuntimeError for a name the project does not declare.
    """
    match context.settings.runtimes, context.runtime:
        case None, None:
            return None
        case Runtimes(default=default), None:
            return default
        case runtimes, name:
            known = runtimes.all if runtimes is not None else ()
            for runtime in known:
                if runtime.name == name:
                    return runtime
            raise UnknownRuntimeError(name, [runtime.name for runtime in known])


def _requirements(owner: str, needs: tuple[str, ...]) -> tuple[Requirement, ...]:
    """Return what *needs* name; raises UnknownNeedError, naming their *owner*."""
    unknown = [need for need in needs if need not in NEEDS]
    if unknown:
        raise UnknownNeedError(owner, unknown[0])
    return tuple(NEEDS[need] for need in needs)


def suite_check(suite: Suite, runtime: Runtime | None) -> Check:
    """Return the check of *suite*, on *runtime* if it is one that runs on any."""
    on = runtime if suite.on_runtime else None
    needs = _requirements(f"suite {suite.name!r}", suite.needs)
    if on is not None:
        needs += _requirements(f"runtime {on.name!r}", on.needs)
    paths = " and ".join(suite.paths) or "every test"
    where = f" (on {on.name}, or {RUNTIME_OPTION})" if on is not None else ""
    return Check(
        Family.TEST,
        suite.name,
        f"Run the {suite.name} tests: {paths}{where}",
        Kind.COMMAND,
        in_environment(
            "pytest",
            *suite.paths,
            *(f"--ignore={path}" for path in suite.ignore),
            "-n",
            suite.workers,
            "-v",
            *((RUNTIME_OPTION, on.name) if on is not None else ()),
        ),
        (*TOOLCHAIN, *needs),
        quick=suite.quick,
        on_runtime=on is not None,
    )


class UnknownNeedError(ValueError):
    """A test suite or runtime names, in `needs`, what no requirement checks."""

    def __init__(self, owner: str, need: str) -> None:
        """Build the error from the suite or runtime, and what it needs."""
        super().__init__(f"{owner} needs {need!r}, not one of: {', '.join(NEEDS)}")
        self.owner = owner
        self.need = need


class UnknownRuntimeError(ValueError):
    """A test runtime the project does not declare was asked for."""

    def __init__(self, name: str | None, known: Sequence[str]) -> None:
        """Build the error from the name asked for and those the project declares."""
        super().__init__(f"no test runtime {name!r}")
        self.name = name
        self.known = tuple(known)
