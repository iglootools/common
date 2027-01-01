"""The `iglootools repo docs depgraph` command."""

from enum import StrEnum, auto
from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import project, relative_path
from iglootools.foundation import rules
from iglootools.foundation.distributions import third_party_imports
from iglootools.projectfacts.metadata import Project
from iglootools.standards.docs import depgraph as depgraphs
from iglootools.standards.docs.cli.app import app
from iglootools.standards.docs.cliwiring import CHECK_OPTION


class GraphFormat(StrEnum):
    """How `repo docs depgraph` prints the module graph."""

    MERMAID = auto()
    ASCII = auto()


def _describe_depgraph_error(error: depgraphs.DepgraphError, document: Path) -> str:
    match error.kind:
        case depgraphs.DepgraphErrorKind.GRAPHVIZ_MISSING:
            return (
                "graphviz is not installed; pydeps needs its `dot`.\n"
                "  macOS:  brew install graphviz\n"
                "  Linux:  apt install graphviz"
            )
        case depgraphs.DepgraphErrorKind.PACKAGE_NOT_FOUND:
            return (
                f"Package {error.detail} is not importable here. Run iglootools in the "
                "project's environment (uv run), or set [tool.iglootools] package."
            )
        case depgraphs.DepgraphErrorKind.PYDEPS_FAILED:
            return f"pydeps failed:\n{error.detail}"
        case depgraphs.DepgraphErrorKind.MARKERS_MISSING:
            return (
                f"{document} has no Module Overview markers. Add these two lines where "
                f"the section goes:\n  {depgraphs.BEGIN_MARKER}"
                f"\n  {depgraphs.END_MARKER}"
            )


@app.command(epilog=rules_epilog(rules.GENERATE_REFERENCES))
def depgraph(
    ctx: typer.Context,
    *,
    check: CHECK_OPTION = False,
    fmt: Annotated[
        GraphFormat | None,
        typer.Option("--format", "-f", help="Print the graph in this format instead."),
    ] = None,
) -> None:
    """
    Regenerate the Module Overview graph in the architecture document from pydeps.

    Needs graphviz installed, and runs in the project's environment so that pydeps can
    import the package.
    """
    proj = project(ctx)
    document = proj.docs.architecture
    shown = relative_path(document, proj.root)
    try:
        mermaid = _module_graph(proj)
        match fmt:
            case GraphFormat.MERMAID:
                say(mermaid)
                return
            case GraphFormat.ASCII:
                say(depgraphs.to_ascii(mermaid))
                return
            case None:
                pass
        current = document.read_text(encoding="utf-8") if document.exists() else ""
        expected = depgraphs.splice(current, depgraphs.module_overview(mermaid))
    except depgraphs.DepgraphError as error:
        warn(_describe_depgraph_error(error, shown))
        raise typer.Exit(1) from None

    if check:
        if current != expected:
            warn(f"The Module Overview in {shown} is out of date.")
            warn("Run `iglootools repo docs depgraph` to regenerate.")
            raise typer.Exit(1)
        say(f"The Module Overview in {shown} is up to date.")
    elif current != expected:
        document.write_text(expected, encoding="utf-8")
        say(f"Updated the Module Overview in {shown}")
    else:
        say(f"The Module Overview in {shown} is already up to date.")


def _module_graph(proj: Project) -> str:
    """Draw the package's module graph, as Mermaid, from pydeps."""
    package_dir = depgraphs.package_directory(proj.package)
    excludes = [
        *proj.docs.depgraph_exclude,
        *third_party_imports(proj.requirements),
    ]
    dot = depgraphs.run_pydeps(depgraphs.pydeps_command(package_dir, excludes))
    return depgraphs.to_mermaid(
        depgraphs.parse_dot(dot),
        is_package=lambda label: (package_dir / label / "__init__.py").exists(),
    )
