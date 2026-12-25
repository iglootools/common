"""The `iglootools docs` commands: generated references, the TOCs, the docs lint."""

from enum import StrEnum, auto
from pathlib import Path
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring import (
    ensure,
    invocation,
    project,
    relative_path,
    rules_epilog,
    say,
    tool_settings,
    warn,
)
from iglootools.docs import (
    clidocs,
    depgraph as depgraphs,
    doclint,
    taskdocs,
    toc as tocs,
    usage,
)
from iglootools.git.local import GitStepError, git
from iglootools.github.client import GitHubError, origin_repository
from iglootools.kebab import kebab
from iglootools.preflight import requirements
from iglootools.process import capture
from iglootools.project import Project

app = typer.Typer(
    help="Generate documentation from the project and check that it is up to date.",
    no_args_is_help=True,
)


class AddWithCheckError(typer.BadParameter):
    """--add was given with --check, which changes nothing."""

    def __init__(self) -> None:
        """Build the error; it has no fields."""
        super().__init__("--add changes files, so it cannot be used with --check.")


def _describe_toc_error(error: tocs.TocError, root: Path) -> str:
    where = relative_path(error.path, root) if error.path else "<input>"
    match error.kind:
        case tocs.TocErrorKind.NO_SECTIONS:
            return f"{where}: no ## or ### heading to put a table of contents before."


@app.command(epilog=rules_epilog(rules.TABLE_OF_CONTENTS))
def toc(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="List missing, duplicated and out-of-date tables of contents and "
            "exit 1; change nothing.",
        ),
    ] = False,
    add: Annotated[
        list[Path] | None,
        typer.Option(
            "--add",
            metavar="FILE",
            help="Give FILE an empty table of contents first, even if it is exempt. "
            "Repeat for several files.",
        ),
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude",
            metavar="GLOB",
            help="Let files matching GLOB, relative to the project root, go without a "
            "table of contents (`content/**`), beside [tool.iglootools.docs]"
            " toc-exclude. Repeat for several globs.",
        ),
    ] = None,
    min_lines: Annotated[
        int,
        typer.Option(
            "--min-lines",
            metavar="N",
            help="Require a table of contents only in documents of at least N lines.",
        ),
    ] = tocs.MIN_LINES,
) -> None:
    """
    Give every Markdown document a table of contents, and keep each one up to date.

    Every Markdown file git tracks under the project root that has a ## or ### heading
    and runs to --min-lines lines needs one block between <!-- toc --> and <!-- tocstop
    -->, filled from those headings. A shorter file's block, if it has one, is kept up
    to date. Exempt: AGENTS.md, CLAUDE.md and SKILL.md, which agents read whole; whole
    generated files, which start with <!-- AUTO-GENERATED; and files matching --exclude.
    Without --check, a missing block is added.
    """
    root = invocation(ctx).root
    if check and add is not None:
        raise AddWithCheckError
    try:
        for path in add or []:
            tocs.add_block(path)
    except tocs.TocError as error:
        warn(_describe_toc_error(error, root))
        raise typer.Exit(1) from None

    found = tocs.survey(
        root,
        [*tool_settings(ctx).toc_exclude, *(exclude or [])],
        min_lines,
    )
    for path in found.duplicated:
        warn(
            f"More than one table of contents: {relative_path(path, root)}; "
            "remove all but the first.",
        )
    if check:
        out_of_date = tocs.stale(found.with_toc)
        for path in found.missing:
            warn(f"No table of contents: {relative_path(path, root)}")
        for path in out_of_date:
            warn(f"Out of date: {relative_path(path, root)}")
        if found.missing or out_of_date:
            warn(
                "Run `iglootools docs toc` to add and regenerate them, or exempt a "
                "file with --exclude.",
            )
        if found.missing or out_of_date or found.duplicated:
            raise typer.Exit(1)
        say(f"{len(found.with_toc)} table(s) of contents up to date.")
    else:
        for path in found.missing:
            tocs.add_block(path)
            say(f"Added a table of contents to {relative_path(path, root)}")
        changed = tocs.regenerate([*found.with_toc, *found.missing])
        for path in changed:
            if path not in found.missing:
                say(f"Updated {relative_path(path, root)}")
        if not changed:
            say(f"{len(found.with_toc)} table(s) of contents already up to date.")
        if found.duplicated:
            raise typer.Exit(1)


class GraphFormat(StrEnum):
    """How `docs depgraph` prints the module graph."""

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
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 if the Module Overview is out of date; change nothing.",
        ),
    ] = False,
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
            warn("Run `iglootools docs depgraph` to regenerate.")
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
        *depgraphs.third_party_imports(proj.requirements),
    ]
    dot = depgraphs.run_pydeps(depgraphs.pydeps_command(package_dir, excludes))
    return depgraphs.to_mermaid(
        depgraphs.parse_dot(dot),
        is_package=lambda label: (package_dir / label / "__init__.py").exists(),
    )


@app.command("cli", epilog=rules_epilog(rules.GENERATE_REFERENCES))
def cli_reference(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 if the CLI reference is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Regenerate the CLI reference from the project's Typer app.

    Runs `typer <cli-module> utils docs` in the project's environment, so the module
    must be importable there.
    """
    proj = project(ctx)
    document = proj.docs.cli_reference
    shown = relative_path(document, proj.root)
    try:
        expected = clidocs.generate(
            clidocs.typer_docs_command(proj.docs.cli_module, proj.docs.cli_name),
        )
    except clidocs.ClidocsError as error:
        warn(f"typer utils docs failed for {proj.docs.cli_module}:\n{error.detail}")
        raise typer.Exit(1) from None
    current = document.read_text(encoding="utf-8") if document.exists() else ""

    if check:
        if current != expected:
            warn(f"The CLI reference in {shown} is out of date.")
            warn("Run `iglootools docs cli` to regenerate.")
            raise typer.Exit(1)
        say(f"The CLI reference in {shown} is up to date.")
    elif current != expected:
        document.parent.mkdir(parents=True, exist_ok=True)
        document.write_text(expected, encoding="utf-8")
        say(f"Updated {shown}")
    else:
        say(f"{shown} is already up to date.")


_DOC_MESSAGES: dict[doclint.DocRule, str] = {
    doclint.DocRule.REQUIRED_DOC: (
        "no {subject}, which the project's shape calls for (layout.md › Write the"
        " documents the project's shape calls for)"
    ),
    doclint.DocRule.GUIDELINES_FORM: (
        "{subject} sits beside a directory of guidelines: move it to {expected}, so"
        " the guidelines take one form (layout.md › Keep the project's guidelines at"
        " conventional paths)"
    ),
    doclint.DocRule.TEMPLATE_SECTIONS: (
        "{subject!r} is missing, not one of the template's, or out of its order:"
        " expected {expected} (documents/)"
    ),
    doclint.DocRule.EXCEPTION_SHAPE: (
        "exception {subject!r} has no {expected!r} (documents/guidelines.md › Hold the"
        " entry file to rules and links)"
    ),
    doclint.DocRule.AGENTS_MD_SIZE: (
        "AGENTS.md has {subject} lines, more than {expected}: keep it a short index"
        " (documents/agents-md.md)"
    ),
    doclint.DocRule.AGENTS_MD_IMPORT: (
        "{subject} imports a file into every session; link to it instead"
        " (documents/agents-md.md)"
    ),
    doclint.DocRule.DOC_TRIO: (
        "{subject} lacks {expected} (documents/domain-architecture-internals.md)"
    ),
    doclint.DocRule.ADR_SHAPE: (
        "{subject!r} lacks {expected} (documents/architecture-decision-record.md)"
    ),
    doclint.DocRule.ADR_APPEND_ONLY: (
        "{subject!r} differs from the default branch's: supersede a decision with a new"
        " entry rather than edit it (documents/architecture-decision-record.md)"
    ),
    doclint.DocRule.RULE_WHY: (
        "rule {subject!r} gives no **Why:** (documents/guidelines.md › State the rule,"
        " then why, then the details)"
    ),
    doclint.DocRule.RULE_CHECKED: (
        "rule {subject!r} needs **Checked by:** and the tasks that check it, or **Not"
        " checked:** and one of {expected} (documents/guidelines.md › Say which check"
        " enforces the rule, or why none does)"
    ),
    doclint.DocRule.BROKEN_LINK: "the link to {subject} leads nowhere",
    doclint.DocRule.SELF_LINK: (
        "{subject} links to this repository by URL; use {expected} (layout.md)"
    ),
    doclint.DocRule.PLAIN_WORDS: (
        "{subject!r} is inflated wording: use a plain word, or drop it (writing.md ›"
        " Write plainly)"
    ),
    doclint.DocRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no documentation rule, or gives no"
        " reason"
    ),
}


def format_doc_finding(finding: doclint.DocFinding) -> str:
    """Return the line reporting *finding*, as `path:line: message [rule]`."""
    message = _DOC_MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
    )
    return (
        f"{finding.path.as_posix()}:{finding.line}: {message} [{kebab(finding.rule)}]"
    )


def _default_branch_adr(root: Path) -> str | None:
    """Return the decision log as origin's default branch has it, or None."""
    try:
        ref = git(root, "rev-parse", "--abbrev-ref", "origin/HEAD").strip()
    except GitStepError:
        ref = "origin/main"
    try:
        return git(root, "show", f"{ref}:{doclint.ADR}")
    except GitStepError:
        return None


@app.command("tasks", epilog=rules_epilog(rules.TASK_REFERENCE))
def task_reference(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when the task reference is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Regenerate the task reference in docs/building-and-testing.md from mise.toml.

    One row per task the project defines, with its description, read from `mise tasks
    --json`: hidden tasks, and those of the global config, of the directories above and
    of mise.local.toml are left out. Fails on a task with no description, which the
    reference could not describe.
    """
    ensure(ctx, (requirements.MISE,))
    root = invocation(ctx).root
    path = root / taskdocs.TASK_DOCUMENT
    if not path.exists():
        warn(f"{taskdocs.TASK_DOCUMENT} not found under {root}.")
        raise typer.Exit(1)
    listed = capture(["mise", "tasks", "--json"], root)
    if listed.returncode != 0:
        warn(f"mise tasks --json failed: {listed.stderr.strip()}")
        raise typer.Exit(1)
    rows = taskdocs.project_tasks(listed.stdout, root)
    if missing := taskdocs.undescribed(rows):
        warn(
            f"These tasks have no description for the reference: {', '.join(missing)}."
            " Give each a `description` in mise.toml (`#MISE description=` in a file"
            " task).",
        )
        raise typer.Exit(1)
    document = path.read_text(encoding="utf-8")
    try:
        wanted = usage.splice(
            document,
            taskdocs.format_table(rows),
            begin_marker=taskdocs.BEGIN_MARKER,
            end_marker=taskdocs.END_MARKER,
        )
    except usage.UsageTableError:
        warn(
            f"{taskdocs.TASK_DOCUMENT} lacks the markers the reference goes between:"
            f" add {taskdocs.BEGIN_MARKER} and {taskdocs.END_MARKER} where it goes.",
        )
        raise typer.Exit(1) from None
    match check, wanted == document:
        case _, True:
            say(f"The task reference in {taskdocs.TASK_DOCUMENT} is up to date.")
        case True, False:
            warn(
                f"The task reference in {taskdocs.TASK_DOCUMENT} is out of date."
                " Run `mise run taskdocs` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            path.write_text(wanted, encoding="utf-8")
            say(f"Updated the task reference in {taskdocs.TASK_DOCUMENT}.")


@app.command("lint", epilog=rules_epilog(rules.DOCS_LINT))
def lint_docs(
    ctx: typer.Context,
    *,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude",
            metavar="GLOB",
            help="Leave the Markdown files matching GLOB, relative to the project root,"
            " unchecked, such as a site's pages (`content/**`), beside"
            " [tool.iglootools.docs] lint-exclude. Repeat for several.",
        ),
    ] = None,
) -> None:
    """
    Check the project's Markdown against the documentation guidelines.

    The documents every project has; AGENTS.md's, CONTRIBUTING.md's and the guidelines
    entry file's sections, in the templates' order; the shape of each exception, rule
    and decision; that domain, architecture and internals link each other; and that
    every relative link and anchor leads somewhere. A finding is silenced by an HTML
    comment, <!-- iglootools: ignore=<rule> <reason> -->, on its line or the one above.
    """
    root = invocation(ctx).root
    tracked = git(root, "ls-files").splitlines()
    try:
        repository: str | None = origin_repository(root).slug
    except GitHubError:
        repository = None
    docs = doclint.read_docs(
        root,
        tracked,
        is_common=project(ctx).name == doclint.COMMON_PACKAGE,
        repository=repository,
        adr_on_default_branch=_default_branch_adr(root),
        exclude=[*tool_settings(ctx).docs_lint_exclude, *(exclude or [])],
    )
    findings = doclint.check_docs(docs)
    for finding in findings:
        say(format_doc_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(f"✓ {len(docs.files)} Markdown file(s) follow the documentation guidelines.")
