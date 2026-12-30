"""
The project a command works on, and what the checks run, read from its pyproject.toml.

Every `[tool.iglootools]` key is listed in iglootools.projectsettings, which the
settings table in guidelines/project-setup/iglootools-cli.md is generated from; a key it
does not list is refused. Every default fits nbkp and photree, so a project writes only
the keys it needs to change. load_project reads what needs a [project] table, and
load_settings what the checks run, which a project that builds no package has too.
"""

import re
import shlex
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path
from typing import Any, TypeIs, cast

from iglootools.projectsettings import (
    COMMAND_FAMILIES,
    KeyProblemKind,
    find_key_problems,
)


def builds_package(pyproject: Mapping[str, object]) -> bool:
    """Whether the project itself is a package, which it can version and publish."""
    return "build-system" in pyproject


def has_python_package(pyproject: Mapping[str, object]) -> bool:
    """
    Whether the project builds a package from Python it tracks (python-tooling.md).

    Its own, or a member of its uv workspace, such as `tools/iglootools-<project>/`.
    """
    tool = cast("Mapping[str, Mapping[str, object]]", pyproject.get("tool", {}))
    return builds_package(pyproject) or "workspace" in tool.get("uv", {})


class ProjectErrorKind(StrEnum):
    """Why the tools cannot work from a pyproject.toml."""

    NO_PYPROJECT = auto()
    NO_PROJECT_NAME = auto()
    INVALID_SETTING = auto()
    UNKNOWN_SETTING = auto()


class ProjectError(ValueError):
    """A pyproject.toml the tools cannot work from."""

    def __init__(
        self,
        kind: ProjectErrorKind,
        path: Path,
        setting: str | None = None,
    ) -> None:
        """Build the error from its kind, the file, and the setting at fault, if any."""
        super().__init__(f"{kind}: {path} {setting or ''}".rstrip())
        self.kind = kind
        self.path = path
        self.setting = setting


@dataclass(frozen=True)
class DocsSettings:
    """`[tool.iglootools.docs]`: what the docs commands generate, and where."""

    cli_module: str
    cli_name: str
    """The program name the CLI reference documents."""
    cli_reference: Path
    architecture: Path
    depgraph_exclude: tuple[str, ...]


DEFAULT_DEMO_SCRIPT = "demo/demo.sh"
"""What `demo record` runs, unless `[tool.iglootools.demo] script` names another."""


@dataclass(frozen=True)
class DemoSettings:
    """`[tool.iglootools.demo]`: how the demo is recorded and published."""

    script: Path
    recording: Path
    window_size: str
    workflow: str
    artifact: str
    cast: str
    readme: Path


@dataclass(frozen=True)
class GitHubSettings:
    """`[tool.iglootools.github]`: where a repository's GitHub settings differ."""

    release_tag_prefixes: tuple[str, ...]
    """Its release tags' prefixes, `v` for `v1.2.0`; the tag ruleset covers each."""


@dataclass(frozen=True)
class Project:
    """The project a command works on, with every setting resolved."""

    root: Path
    name: str
    """The [project] name, which is also the distribution name."""
    package: str
    """The import name of the project's top-level package."""
    requirements: tuple[str, ...]
    """[project] dependencies and every optional-dependencies extra, as written."""
    fallback_version: str | None
    """[tool.uv-dynamic-versioning] fallback-version, when the project sets one."""
    docs: DocsSettings
    demo: DemoSettings
    github: GitHubSettings


def load_project(root: Path) -> Project:
    """
    Read *root*/pyproject.toml. Paths in the result are absolute, under *root*.

    Raises ProjectError: NO_PYPROJECT, NO_PROJECT_NAME, INVALID_SETTING for a key of
    the wrong shape, or UNKNOWN_SETTING for a key no setting has.
    """
    path = root / "pyproject.toml"
    try:
        pyproject = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ProjectError(ProjectErrorKind.NO_PYPROJECT, path) from None
    project_table: dict[str, Any] = pyproject.get("project", {})
    tool: dict[str, Any] = pyproject.get("tool", {})
    settings = _iglootools_table(tool, path)
    name = _project_name(project_table, path)
    package = (
        _string(settings, "package", path, None) or re.sub(r"[-.]+", "_", name).lower()
    )
    return Project(
        root=root,
        name=name,
        package=package,
        requirements=(
            *project_table.get("dependencies", []),
            *(
                requirement
                for extra in project_table.get("optional-dependencies", {}).values()
                for requirement in extra
            ),
        ),
        fallback_version=tool.get("uv-dynamic-versioning", {}).get("fallback-version"),
        docs=_docs_settings(settings.get("docs", {}), root, package, name, path),
        demo=_demo_settings(settings.get("demo", {}), root, path),
        github=_github_settings(settings.get("github", {}), path),
    )


def parse_github_settings(text: str, path: Path) -> GitHubSettings:
    """
    Read `[tool.iglootools.github]` from the text of a pyproject.toml, read from *path*.

    Defaults for every key when the table, or the file's whole `[tool]`, is missing.
    Raises ProjectError(INVALID_SETTING) for a key of the wrong shape,
    ProjectError(UNKNOWN_SETTING) for a key no setting has, and
    tomllib.TOMLDecodeError for text that is not TOML.
    """
    tool: dict[str, Any] = tomllib.loads(text).get("tool", {})
    return _github_settings(_iglootools_table(tool, path).get("github", {}), path)


def _github_settings(table: dict[str, Any], path: Path) -> GitHubSettings:
    prefixes = _strings(table, "release-tag-prefixes", path) or ("v",)
    if not all(prefixes):
        raise ProjectError(
            ProjectErrorKind.INVALID_SETTING,
            path,
            "release-tag-prefixes",
        )
    return GitHubSettings(release_tag_prefixes=prefixes)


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
    table = _iglootools_table(tool, path)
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
        toc_exclude=_strings(docs, "toc-exclude", path),
        docs_lint_exclude=_strings(docs, "lint-exclude", path),
        published=_strings(table.get("git", {}), "published", path),
        dead_code_paths=_strings(python, "dead-code-paths", path) or None,
        renovate_presets=_strings(table.get("renovate", {}), "presets", path),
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
        hand_written_workflows=_strings(workflows, "hand-written", path),
        retries=tuple(_retry(name, retry, path) for name, retry in retries.items()),
        demo_script=_string(demo, "script", path, DEFAULT_DEMO_SCRIPT),
        demo_apt_packages=(
            _strings(demo, "apt-packages", path) if "apt-packages" in demo else None
        ),
        link_paths=_globs(links, "paths", path) if "paths" in links else None,
    )


def _iglootools_table(tool: dict[str, Any], path: Path) -> dict[str, Any]:
    """
    Return `[tool.iglootools]`, empty when the file has none.

    Raises ProjectError(UNKNOWN_SETTING) for a key no setting has, which would
    otherwise be ignored without a word, and ProjectError(INVALID_SETTING) for a value
    where settings need a table.
    """
    table: dict[str, Any] = tool.get("iglootools", {})
    problems = find_key_problems(table)
    if not problems:
        return table
    else:
        raise ProjectError(_error_kind(problems[0].kind), path, problems[0].key)


def _error_kind(kind: KeyProblemKind) -> ProjectErrorKind:
    match kind:
        case KeyProblemKind.UNKNOWN:
            return ProjectErrorKind.UNKNOWN_SETTING
        case KeyProblemKind.NOT_A_TABLE:
            return ProjectErrorKind.INVALID_SETTING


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
    default = runtimes.get(_string(test, "default-runtime", path, ""))
    if default is None:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "default-runtime")
    return Runtimes(default, tuple(runtimes.values()))


def _runtime(name: str, table: object, path: Path) -> Runtime:
    if not isinstance(table, dict) or _SLUG.fullmatch(name) is None:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, f"runtimes.{name}")
    return Runtime(name, _strings(cast("dict[str, Any]", table), "needs", path))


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
    argv = _argv(_string(command, "run", path, ""))
    if not argv:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "run")
    return OwnCommand(family, name, argv, _string(command, "description", path, ""))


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
    days = _count(retry, "days", path, DEFAULT_RETRY_DAYS, MOST_RETRY_DAYS)
    max_retries = _count(retry, "max-retries", path, MOST_RETRIES, MOST_RETRIES)
    when = _string(retry, "when", path, None)
    if when is None or when not in set(RetryWhen):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "when")
    if when == RetryWhen.FAILED and "max-retries" not in retry:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "max-retries")
    return RetryPolicy(name, RetryWhen(when), days, max_retries)


def _suite(name: str, table: object, path: Path, *, has_runtimes: bool) -> Suite:
    if not isinstance(table, dict):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, f"suites.{name}")
    suite = cast("dict[str, Any]", table)
    on_runtime = _boolean(suite, "on-runtime", path)
    if on_runtime and not has_runtimes:
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "on-runtime")
    return Suite(
        name=name,
        paths=_strings(suite, "paths", path),
        ignore=_strings(suite, "ignore", path),
        workers=_string(suite, "workers", path, "auto"),
        quick=_boolean(suite, "quick", path),
        needs=_strings(suite, "needs", path),
        on_runtime=on_runtime,
    )


def _project_name(project_table: dict[str, Any], path: Path) -> str:
    match project_table.get("name"):
        case str(name) if name:
            return name
        case _:
            raise ProjectError(ProjectErrorKind.NO_PROJECT_NAME, path)


def _docs_settings(
    table: dict[str, Any],
    root: Path,
    package: str,
    name: str,
    path: Path,
) -> DocsSettings:
    return DocsSettings(
        cli_module=_string(table, "cli-module", path, f"{package}.cli"),
        cli_name=_string(table, "cli-name", path, name),
        cli_reference=root
        / _string(table, "cli-reference", path, "docs/cli-reference.md"),
        architecture=root
        / _string(table, "architecture", path, "docs/architecture.md"),
        depgraph_exclude=_strings(table, "depgraph-exclude", path),
    )


def _demo_settings(table: dict[str, Any], root: Path, path: Path) -> DemoSettings:
    return DemoSettings(
        script=root / _string(table, "script", path, DEFAULT_DEMO_SCRIPT),
        recording=root / _string(table, "recording", path, "demo/demo.cast"),
        window_size=_string(table, "window-size", path, "160x45"),
        workflow=_string(table, "workflow", path, "demo.yml"),
        artifact=_string(table, "artifact", path, "demo-recording"),
        cast=_string(table, "cast", path, "demo.cast"),
        readme=root / _string(table, "readme", path, "README.md"),
    )


def _string[D: str | None](
    table: dict[str, Any],
    key: str,
    path: Path,
    default: D,
) -> str | D:
    match table.get(key, default):
        case str(value) if value:
            return value
        case None if default is None:
            return default
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)


def _boolean(table: dict[str, Any], key: str, path: Path) -> bool:
    match table.get(key, False):
        case bool(value):
            return value
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)


def _count(
    table: dict[str, Any],
    key: str,
    path: Path,
    default: int,
    most: int,
) -> int:
    """Return the whole number at *key*, which must be from 1 to *most*."""
    match table.get(key, default):
        case bool():
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)
        case int(value) if 1 <= value <= most:
            return value
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)


def _is_strings(value: object) -> TypeIs[list[str]]:
    return isinstance(value, list) and all(
        isinstance(item, str) for item in cast("list[object]", value)
    )


def _globs(table: dict[str, Any], key: str, path: Path) -> tuple[str, ...]:
    """
    Return the non-empty list of globs at *key*.

    The shared link checker takes them as one string, separated by spaces, and quotes
    each one: a glob holding a space or a quote, or no glob at all, is an error.
    """
    globs = _strings(table, key, path)
    if not globs or any(re.search(r"[\s'\"]", glob) or not glob for glob in globs):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)
    return globs


def _strings(table: dict[str, Any], key: str, path: Path) -> tuple[str, ...]:
    match table.get(key, []):
        case values if _is_strings(values):
            return tuple(values)
        case _:
            raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, key)
