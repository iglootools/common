"""What the checks run, read from `[tool.iglootools]`."""

import re
import shlex
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

from iglootools.projectfacts.declared import COMMAND_FAMILIES
from iglootools.projectfacts.errors import ProjectError, ProjectErrorKind
from iglootools.projectfacts.reading import (
    read_boolean,
    read_count,
    read_globs,
    read_iglootools_table,
    read_string,
    read_strings,
)

DEFAULT_DEMO_SCRIPT = "demo/demo.sh"
"""What `repo demo record` runs, unless `[tool.iglootools.demo] script` says."""


@dataclass(frozen=True)
class Suite:
    """`[tool.iglootools.test.suites.<name>]`: one pytest run, and when it runs."""

    name: str
    paths: tuple[str, ...]
    ignore: tuple[str, ...]
    workers: str
    """pytest-xdist's `-n`: `auto`, or a number; `0` runs in one process."""
    quick: bool
    """Whether preflight-quick runs it, not only preflight."""
    needs: tuple[str, ...]
    """What it needs beyond the toolchain, such as `docker`, checked before it runs."""
    on_runtime: bool = False
    """Whether it runs against a test runtime, which pytest is then told."""


@dataclass(frozen=True)
class Runtime:
    """`[tool.iglootools.test.runtimes.<name>]`: what test suites can run against."""

    name: str
    needs: tuple[str, ...]
    """What a suite needs to run on it, as Suite.needs, checked with the suite's."""


@dataclass(frozen=True)
class Runtimes:
    """The project's test runtimes, and the one that runs unless another is named."""

    default: Runtime
    all: tuple[Runtime, ...]


@dataclass(frozen=True)
class OwnCommand:
    """`[tool.iglootools.commands.<family>.<name>]`: a command of the project's own."""

    family: str
    """When it runs, one of COMMAND_FAMILIES."""
    name: str
    argv: tuple[str, ...]
    description: str


class RetryWhen(StrEnum):
    """The type of failure that is retried, as the setting spells it."""

    NO_RUNNER = "no-runner"
    """GitHub had no runner free for its jobs, so it failed them without a try."""
    FAILED = "failed"
    """Any failure, a lack of runner included."""


DEFAULT_RETRY_DAYS = 3


MOST_RETRIES = 50
"""How many times GitHub lets one run be run again."""


MOST_RETRY_DAYS = 6
"""How long MOST_RETRIES last, with a try every 3 hours."""


@dataclass(frozen=True)
class RetryPolicy:
    """`[tool.iglootools.workflows.retry.<name>]`: when a scheduled run is retried."""

    workflow: str
    """The workflow's name, which is its file's without `.yml`."""
    when: RetryWhen
    days: int = DEFAULT_RETRY_DAYS
    """How long after its first try a run is still retried."""
    max_retries: int = MOST_RETRIES


@dataclass(frozen=True)
class Settings:
    """What the checks run, read from `[tool.iglootools]`, defaults applied."""

    toc_exclude: tuple[str, ...] = ()
    docs_lint_exclude: tuple[str, ...] = ()
    published: tuple[str, ...] = ()
    dead_code_paths: tuple[str, ...] | None = None
    """None: the package's directory, tests and tools, those that exist."""
    renovate_presets: tuple[str, ...] = ()
    suites: tuple[Suite, ...] | None = None
    """None: one suite, `pytest`, running every test, quick."""
    runtimes: Runtimes | None = None
    """None: no suite runs against a test runtime."""
    commands: tuple[OwnCommand, ...] = ()
    """The project's own commands, in the order of COMMAND_FAMILIES."""
    hand_written_workflows: tuple[str, ...] = ()
    """The workflows common generates that the project writes by hand, by file name."""
    retries: tuple[RetryPolicy, ...] = ()
    """The workflows whose failed scheduled runs are retried, and when."""
    demo_script: str = DEFAULT_DEMO_SCRIPT
    """The demo's script, relative to the root: a project that tracks it has a demo."""
    demo_apt_packages: tuple[str, ...] | None = None
    """The demo's system packages; None leaves the shared demo workflow's default."""
    link_paths: tuple[str, ...] | None = None
    """The globs the link checker checks; None leaves the shared workflow's default."""

    def commands_of(self, *families: str) -> tuple[OwnCommand, ...]:
        """Return the project's own commands of *families*."""
        return tuple(c for c in self.commands if c.family in families)


def load_settings(root: Path) -> Settings:
    """
    Read what the checks run from *root*/pyproject.toml; defaults without one.

    Raises ProjectError(INVALID_SETTING) for a key of the wrong shape, and
    ProjectError(UNKNOWN_SETTING) for a key no setting has.
    """
    path = root / "pyproject.toml"
    try:
        pyproject = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    tool: dict[str, Any] = pyproject.get("tool", {})
    table = read_iglootools_table(tool, path)
    docs: dict[str, Any] = table.get("docs", {})
    python: dict[str, Any] = table.get("python", {})
    test: dict[str, Any] = table.get("test", {})
    suites: dict[str, Any] = test.get("suites", {})
    runtimes = _runtimes(test, path)
    commands: dict[str, dict[str, Any]] = table.get("commands", {})
    demo: dict[str, Any] = table.get("demo", {})
    links: dict[str, Any] = table.get("links", {})
    workflows: dict[str, Any] = table.get("workflows", {})
    retries: dict[str, Any] = workflows.get("retry", {})
    return Settings(
        toc_exclude=read_strings(docs, "toc-exclude", path),
        docs_lint_exclude=read_strings(docs, "lint-exclude", path),
        published=read_strings(table.get("git", {}), "published", path),
        dead_code_paths=read_strings(python, "dead-code-paths", path) or None,
        renovate_presets=read_strings(table.get("renovate", {}), "presets", path),
        suites=tuple(
            _suite(name, suite, path, has_runtimes=runtimes is not None)
            for name, suite in suites.items()
        )
        or None,
        runtimes=runtimes,
        commands=tuple(
            _own_command(family, name, command, path)
            for family in COMMAND_FAMILIES
            for name, command in commands.get(family, {}).items()
        ),
        hand_written_workflows=read_strings(workflows, "hand-written", path),
        retries=tuple(_retry(name, retry, path) for name, retry in retries.items()),
        demo_script=read_string(demo, "script", path, DEFAULT_DEMO_SCRIPT),
        demo_apt_packages=(
            read_strings(demo, "apt-packages", path) if "apt-packages" in demo else None
        ),
        link_paths=read_globs(links, "paths", path) if "paths" in links else None,
    )


_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def _runtimes(test: dict[str, Any], path: Path) -> Runtimes | None:
    """
    Return the test runtimes of `[tool.iglootools.test]`, None when it has none.

    Which exist is the project's business. Raises ProjectError(INVALID_SETTING) for a
    name that is no slug, since it is given on the command line, and for a
    `default-runtime` that is missing or not among them.
    """
    tables: dict[str, Any] = test.get("runtimes", {})
    if not tables and "default-runtime" not in test:
        return None
    runtimes = {name: _runtime(name, table, path) for name, table in tables.items()}
    default = runtimes.get(read_string(test, "default-runtime", path, ""))
    if default is None:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "default-runtime")
    return Runtimes(default, tuple(runtimes.values()))


def _runtime(name: str, table: object, path: Path) -> Runtime:
    if not isinstance(table, dict) or _SLUG.fullmatch(name) is None:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, f"runtimes.{name}")
    return Runtime(name, read_strings(cast("dict[str, Any]", table), "needs", path))


def _own_command(family: str, name: str, table: object, path: Path) -> OwnCommand:
    """
    Return the project's own command *name* of *family*.

    Raises ProjectError(INVALID_SETTING) for a name that is no slug, since it is given
    on the command line, and for a `run` or `description` that is missing or empty.
    """
    if not isinstance(table, dict) or _SLUG.fullmatch(name) is None:
        raise ProjectError(
            ProjectErrorKind.INVALID_SETTING,
            path,
            f"commands.{family}.{name}",
        )
    command = cast("dict[str, Any]", table)
    argv = _argv(read_string(command, "run", path, ""))
    if not argv:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "run")
    return OwnCommand(family, name, argv, read_string(command, "description", path, ""))


def _argv(run: str) -> tuple[str, ...]:
    """Return the words of *run*, none when a quote is left open."""
    try:
        return tuple(shlex.split(run))
    except ValueError:
        return ()


def _retry(name: str, table: object, path: Path) -> RetryPolicy:
    """
    Return the retry policy of the workflow *name*.

    Raises ProjectError(INVALID_SETTING) for a value it does not take; without `when`,
    since the project says itself which failures it wants retried; and for
    `when = "failed"` without `max-retries`, which would repeat a real failure for days.
    """
    if not isinstance(table, dict):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, f"retry.{name}")
    retry = cast("dict[str, Any]", table)
    days = read_count(retry, "days", path, DEFAULT_RETRY_DAYS, MOST_RETRY_DAYS)
    max_retries = read_count(retry, "max-retries", path, MOST_RETRIES, MOST_RETRIES)
    when = read_string(retry, "when", path, None)
    if when is None or when not in set(RetryWhen):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "when")
    if when == RetryWhen.FAILED and "max-retries" not in retry:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "max-retries")
    return RetryPolicy(name, RetryWhen(when), days, max_retries)


def _suite(name: str, table: object, path: Path, *, has_runtimes: bool) -> Suite:
    if not isinstance(table, dict):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, f"suites.{name}")
    suite = cast("dict[str, Any]", table)
    on_runtime = read_boolean(suite, "on-runtime", path)
    if on_runtime and not has_runtimes:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "on-runtime")
    return Suite(
        name=name,
        paths=read_strings(suite, "paths", path),
        ignore=read_strings(suite, "ignore", path),
        workers=read_string(suite, "workers", path, "auto"),
        quick=read_boolean(suite, "quick", path),
        needs=read_strings(suite, "needs", path),
        on_runtime=on_runtime,
    )
