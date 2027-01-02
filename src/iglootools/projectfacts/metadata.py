"""The project a command works on: what its pyproject.toml says it is."""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from iglootools.projectfacts.errors import ProjectError, ProjectErrorKind
from iglootools.projectfacts.reading import (
    read_iglootools_table,
    read_string,
    read_strings,
)
from iglootools.projectfacts.settings import DEFAULT_DEMO_SCRIPT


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


@dataclass(frozen=True)
class DocsSettings:
    """`[tool.iglootools.docs]`: what the docs commands generate, and where."""

    cli_module: str
    cli_name: str
    """The program name the CLI reference documents."""
    cli_reference: Path
    architecture: Path
    depgraph_exclude: tuple[str, ...]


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
    public_images: tuple[str, ...] = ()
    """The images it publishes to ghcr.io, under its owner, for anyone to pull."""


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
    settings = read_iglootools_table(tool, path)
    name = _project_name(project_table, path)
    package = (
        read_string(settings, "package", path, None)
        or re.sub(r"[-.]+", "_", name).lower()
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
    return _github_settings(read_iglootools_table(tool, path).get("github", {}), path)


_IMAGE_NAME = re.compile(r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*")
"""An image's name without its registry, owner or tag, as ghcr.io accepts it."""


def _github_settings(table: dict[str, Any], path: Path) -> GitHubSettings:
    prefixes = read_strings(table, "release-tag-prefixes", path) or ("v",)
    if not all(prefixes):
        raise ProjectError(
            ProjectErrorKind.INVALID_SETTING,
            path,
            "release-tag-prefixes",
        )
    images = read_strings(table, "public-images", path)
    if not all(_IMAGE_NAME.fullmatch(image) for image in images):
        raise ProjectError(ProjectErrorKind.INVALID_SETTING, path, "public-images")
    return GitHubSettings(release_tag_prefixes=prefixes, public_images=images)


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
        cli_module=read_string(table, "cli-module", path, f"{package}.cli"),
        cli_name=read_string(table, "cli-name", path, name),
        cli_reference=root
        / read_string(table, "cli-reference", path, "docs/cli-reference.md"),
        architecture=root
        / read_string(table, "architecture", path, "docs/architecture.md"),
        depgraph_exclude=read_strings(table, "depgraph-exclude", path),
    )


def _demo_settings(table: dict[str, Any], root: Path, path: Path) -> DemoSettings:
    return DemoSettings(
        script=root / read_string(table, "script", path, DEFAULT_DEMO_SCRIPT),
        recording=root / read_string(table, "recording", path, "demo/demo.cast"),
        window_size=read_string(table, "window-size", path, "160x45"),
        workflow=read_string(table, "workflow", path, "demo.yml"),
        artifact=read_string(table, "artifact", path, "demo-recording"),
        cast=read_string(table, "cast", path, "demo.cast"),
        readme=root / read_string(table, "readme", path, "README.md"),
    )
