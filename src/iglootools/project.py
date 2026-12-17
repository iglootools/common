"""
The project a command works on, read from its pyproject.toml.

Every setting has a default that fits nbkp and photree, so a project only writes the
`[tool.iglootools]` keys it needs to change:

    [tool.iglootools]
    package = "nbkp"                            # default: [project] name, importable

    [tool.iglootools.docs]
    cli-module = "nbkp.cli"                     # default: <package>.cli
    cli-name = "nbkp"                           # default: [project] name
    cli-reference = "docs/cli-reference.md"
    architecture = "docs/architecture.md"
    depgraph-exclude = ["nbkp.templates"]       # default: none

    [tool.iglootools.github]
    release-tag-prefixes = ["v"]                # what the release tag ruleset covers

    [tool.iglootools.demo]
    script = "demo/demo.sh"                     # what `demo record` runs
    recording = "demo/demo.cast"                # where it writes the cast
    window-size = "160x45"
    workflow = "demo.yml"
    artifact = "demo-recording"
    cast = "demo.cast"
    readme = "README.md"

What the checks run (guidelines/project-setup/checks.md) is read by load_settings,
which needs no [project] table, so a project that builds no package has it too:

    [tool.iglootools.docs]
    toc-exclude = ["marketing/**"]              # what `docs toc` leaves alone
    lint-exclude = ["content/**"]               # what `docs lint` leaves alone

    [tool.iglootools.git]
    published = ["content/**"]                  # `lint-commits --published`

    [tool.iglootools.python]
    dead-code-paths = ["nbkp", "tests"]         # default: package, tests, build-scripts

    [tool.iglootools.renovate]
    presets = ["renovate/base.json"]            # validated beside renovate.json

    [tool.iglootools.test.suites.unit]          # a table per suite; default: `pytest`
    paths = ["tests/"]
    ignore = ["tests/integration_docker/"]
    workers = "auto"                            # pytest -n; "0" runs in one process
    quick = true                                # run by preflight-quick
    needs = ["docker"]                          # requirements checked before it runs

    [tool.iglootools.tasks]                     # own mise tasks, per family
    lint = ["lint-configdocs"]
    gen = ["configdocs"]
    preflight = ["build"]                       # full preflight only

    [tool.iglootools.workflows]                 # `github-workflows generate`
    hand-written = ["check-links.yml"]          # generated workflows written by hand

    [tool.iglootools.demo]
    apt-packages = ["pv", "tree"]               # default: the shared demo workflow's

    [tool.iglootools.links]
    paths = ["./docs/**/*.md", "./README.md"]   # default: every Markdown file
"""

import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, TypeIs, cast


class ProjectErrorKind(StrEnum):
    """Why the tools cannot work from a pyproject.toml."""

    NO_PYPROJECT = "no-pyproject"
    NO_PROJECT_NAME = "no-project-name"
    INVALID_SETTING = "invalid-setting"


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
    """Read *root*/pyproject.toml. Paths in the result are absolute, under *root*."""
    path = root / "pyproject.toml"
    try:
        pyproject = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ProjectError(ProjectErrorKind.NO_PYPROJECT, path) from None
    project_table: dict[str, Any] = pyproject.get("project", {})
    tool: dict[str, Any] = pyproject.get("tool", {})
    settings: dict[str, Any] = tool.get("iglootools", {})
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
    Raises ProjectError(INVALID_SETTING) for a key of the wrong shape, and
    tomllib.TOMLDecodeError for text that is not TOML.
    """
    tool: dict[str, Any] = tomllib.loads(text).get("tool", {})
    return _github_settings(tool.get("iglootools", {}).get("github", {}), path)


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


TASK_FAMILIES = ("lint", "fmt", "gen", "lock", "test", "test-quick", "preflight")
"""
The keys of `[tool.iglootools.tasks]`: the families a project's own mise tasks extend.

`test-quick` tasks run with the quick tests, so in both preflights; `preflight` tasks
in the full preflight only.
"""


@dataclass(frozen=True)
class Settings:
    """What the checks run, read from `[tool.iglootools]`, defaults applied."""

    toc_exclude: tuple[str, ...] = ()
    docs_lint_exclude: tuple[str, ...] = ()
    published: tuple[str, ...] = ()
    dead_code_paths: tuple[str, ...] | None = None
    """None: the package's directory, tests and build-scripts, those that exist."""
    renovate_presets: tuple[str, ...] = ()
    suites: tuple[Suite, ...] | None = None
    """None: one suite, `pytest`, running every test, quick."""
    tasks: tuple[tuple[str, tuple[str, ...]], ...] = ()
    """The project's own mise tasks, by the family they extend, in TASK_FAMILIES."""
    hand_written_workflows: tuple[str, ...] = ()
    """The workflows common generates that the project writes by hand, by file name."""
    demo_script: str = DEFAULT_DEMO_SCRIPT
    """The demo's script, relative to the root: a project that tracks it has a demo."""
    demo_apt_packages: tuple[str, ...] | None = None
    """The demo's system packages; None leaves the shared demo workflow's default."""
    link_paths: tuple[str, ...] | None = None
    """The globs the link checker checks; None leaves the shared workflow's default."""


def load_settings(root: Path) -> Settings:
    """
    Read what the checks run from *root*/pyproject.toml; defaults without one.

    Raises ProjectError(INVALID_SETTING) for a key of the wrong shape.
    """
    path = root / "pyproject.toml"
    try:
        pyproject = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    tool: dict[str, Any] = pyproject.get("tool", {})
    table: dict[str, Any] = tool.get("iglootools", {})
    docs: dict[str, Any] = table.get("docs", {})
    python: dict[str, Any] = table.get("python", {})
    suites: dict[str, Any] = table.get("test", {}).get("suites", {})
    tasks: dict[str, Any] = table.get("tasks", {})
    demo: dict[str, Any] = table.get("demo", {})
    links: dict[str, Any] = table.get("links", {})
    unknown = sorted(set(tasks) - set(TASK_FAMILIES))
    if unknown:
        setting = f"tasks.{unknown[0]}"
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, setting)
    return Settings(
        toc_exclude=_strings(docs, "toc-exclude", path),
        docs_lint_exclude=_strings(docs, "lint-exclude", path),
        published=_strings(table.get("git", {}), "published", path),
        dead_code_paths=_strings(python, "dead-code-paths", path) or None,
        renovate_presets=_strings(table.get("renovate", {}), "presets", path),
        suites=tuple(_suite(name, suite, path) for name, suite in suites.items())
        or None,
        tasks=tuple(
            (family, _strings(tasks, family, path))
            for family in TASK_FAMILIES
            if family in tasks
        ),
        hand_written_workflows=_strings(
            table.get("workflows", {}),
            "hand-written",
            path,
        ),
        demo_script=_string(demo, "script", path, DEFAULT_DEMO_SCRIPT),
        demo_apt_packages=(
            _strings(demo, "apt-packages", path) if "apt-packages" in demo else None
        ),
        link_paths=_globs(links, "paths", path) if "paths" in links else None,
    )


def _suite(name: str, table: object, path: Path) -> Suite:
    if not isinstance(table, dict):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, f"suites.{name}")
    suite = cast("dict[str, Any]", table)
    quick = suite.get("quick", False)
    if not isinstance(quick, bool):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "quick")
    return Suite(
        name=name,
        paths=_strings(suite, "paths", path),
        ignore=_strings(suite, "ignore", path),
        workers=_string(suite, "workers", path, "auto"),
        quick=quick,
        needs=_strings(suite, "needs", path),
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
