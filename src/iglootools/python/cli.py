"""The `iglootools python` commands: build, reinstall, versions."""

from datetime import UTC, datetime
from pathlib import Path
from textwrap import indent
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, project, relative_path
from iglootools.git.local import git
from iglootools.kebab import kebab
from iglootools.project.metadata import Project
from iglootools.python import (
    codelint,
    declaredimports,
    devversion,
    environment,
    verifyversion,
)

app = typer.Typer(
    help="Build and check a Python project managed with uv.",
    no_args_is_help=True,
)


def _describe_error(error: verifyversion.VerifyVersionError, root: Path) -> str:
    wheel = relative_path(error.wheel, root)
    match error.kind:
        case verifyversion.VerifyVersionErrorKind.NO_METADATA:
            return f"{wheel} has no .dist-info/METADATA; it is not a valid wheel."
        case verifyversion.VerifyVersionErrorKind.NO_VERSION_FIELD:
            return f"{wheel}: its METADATA has no Version field."


@app.command("verify-version", epilog=rules_epilog(rules.GUARD_ZERO_RELEASE))
def verify_version(
    ctx: typer.Context,
    dist_dir: Annotated[
        Path,
        typer.Option("--dist-dir", help="Directory holding the built wheels."),
    ] = Path("dist"),
) -> None:
    """
    Fail if a built wheel carries the dynamic-versioning fallback version.

    The fallback is tool.uv-dynamic-versioning.fallback-version in pyproject.toml. A
    wheel that carries it was built without git history or tags.
    """
    proj = project(ctx)
    if proj.fallback_version is None:
        warn(
            "pyproject.toml sets no [tool.uv-dynamic-versioning] fallback-version, "
            "so there is no fallback version to guard against.",
        )
        raise typer.Exit(1)
    _verify_or_exit(
        proj,
        dist_dir if dist_dir.is_absolute() else proj.root / dist_dir,
        proj.fallback_version,
    )


def _verify_or_exit(proj: Project, directory: Path, fallback_version: str) -> None:
    """Exit with 1 unless every wheel in *directory* has a version of its own."""
    shown = relative_path(directory, proj.root)
    try:
        versions = verifyversion.wheel_versions(directory)
    except verifyversion.VerifyVersionError as error:
        warn(_describe_error(error, proj.root))
        raise typer.Exit(1) from None

    # An empty directory fails rather than passing silently, or the guard is defeated by
    # the very situation it exists to catch: a build that did not produce its wheels.
    if not versions:
        warn(f"No wheel found in {shown}/, so there is nothing to verify.")
        raise typer.Exit(1)
    for found in versions:
        say(f"{found.wheel.name}: {found.version}")
    fallbacks = [f for f in versions if f.version == fallback_version]
    if fallbacks:
        warn(
            f"\n{len(fallbacks)} wheel(s) carry fallback-version "
            f"{fallback_version}, so the build could not see git tags or history:",
        )
        warn(
            indent(
                "\n".join(str(relative_path(f.wheel, proj.root)) for f in fallbacks),
                "  ",
            ),
        )
        warn(
            "\nCheck that the checkout has full history and tags "
            "(fetch-depth: 0, fetch-tags: true).",
        )
        raise typer.Exit(1)


def _failed(error: environment.EnvironmentCommandError) -> typer.Exit:
    warn(f"{' '.join(error.command)} failed with exit status {error.status}.")
    return typer.Exit(1)


@app.command(epilog=rules_epilog(rules.BUILD_AND_VERIFY, rules.GUARD_ZERO_RELEASE))
def build(ctx: typer.Context) -> None:
    """
    Build the sdist and wheel into an emptied dist/, and check the wheel's version.

    Where pyproject.toml sets a fallback version, fails if the wheel carries it, as
    `iglootools python verify-version` does.
    """
    proj = project(ctx)
    try:
        built = environment.build(proj.root)
    except environment.EnvironmentCommandError as error:
        raise _failed(error) from None
    for path in built:
        say(f"Built {relative_path(path, proj.root)}")
    if proj.fallback_version is not None:
        _verify_or_exit(proj, proj.root / "dist", proj.fallback_version)


@app.command(epilog=rules_epilog(rules.INSTALL_TASKS))
def reinstall(ctx: typer.Context) -> None:
    """
    Delete .venv and reinstall the locked dependencies from scratch.

    Only needed for an environment changed by hand, such as with `uv pip install`; mise
    already re-syncs whenever uv.lock or pyproject.toml changes.
    """
    proj = project(ctx)
    try:
        environment.reinstall(proj.root)
    except environment.EnvironmentCommandError as error:
        raise _failed(error) from None
    say("Reinstalled .venv from uv.lock.")


@app.command("dev-version", epilog=rules_epilog(rules.REHEARSE_ON_TEST_PYPI))
def dev_version_cmd(ctx: typer.Context) -> None:
    """
    Print a throwaway version for a Test PyPI rehearsal: <last release>.dev<UTC time>.

    The last release is the nearest v* tag reachable from HEAD, 0.0.0 without one.
    publish-test.yml passes it to the build as UV_DYNAMIC_VERSIONING_BYPASS.
    """
    root = invocation(ctx).root
    say(
        devversion.compute_dev_version(
            devversion.latest_release_tag(root),
            datetime.now(UTC),
        ),
    )


_CODE_MESSAGES: dict[codelint.CodeRule, str] = {
    codelint.CodeRule.FROZEN_DATACLASS: (
        "data class {subject} is mutable; use {expected} (python.md › Freeze every data"
        " class)"
    ),
    codelint.CodeRule.EXIT_CODE: (
        "exits with {subject}; a command exits with 0, 1 or 2 (cli.md › Exit with 0,"
        " 1 or 2)"
    ),
    codelint.CodeRule.NETWORK_TIMEOUT: (
        "{subject} is called without a timeout, so it can wait for ever (resilience.md"
        " › Bound every network operation with a timeout)"
    ),
    codelint.CodeRule.OUTPUT_OPTION: (
        "option {subject} has no short form; declare {expected} (cli.md › Select the"
        " output format with -o/--output)"
    ),
    codelint.CodeRule.UNDECLARED_IMPORT: (
        "imports {subject}, which the package does not declare, so its users may not"
        " have it (python-tooling.md › Import only what the published package"
        " declares)"
    ),
    codelint.CodeRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no code rule, or gives no reason"
    ),
    codelint.CodeRule.SYNTAX_ERROR: "does not parse: {subject}",
}


def format_code_finding(finding: codelint.CodeFinding) -> str:
    """Return the line reporting *finding*, as `path:line: message [rule]`."""
    message = _CODE_MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
    )
    return (
        f"{finding.path.as_posix()}:{finding.line}: {message} [{kebab(finding.rule)}]"
    )


@app.command("lint", epilog=rules_epilog(rules.PYTHON_LINT))
def lint_code(ctx: typer.Context) -> None:
    """
    Check the tracked Python files for what the coding guidelines ask and ruff cannot.

    Frozen data classes, exit codes 0, 1 and 2, a timeout on every network call,
    -o/--output and -f/--file, and imports the published package declares, which it
    looks up in the environment it runs in. A finding is silenced by a comment on its
    line or the one above: # iglootools: ignore=<rule> <reason>.
    """
    proj = project(ctx)
    root = proj.root
    published = declaredimports.published_package(
        proj.package,
        proj.requirements,
        in_src=(root / "src" / proj.package).is_dir(),
    )
    paths = codelint.python_files(git(root, "ls-files").splitlines())
    findings = codelint.check_files(
        {Path(path): (root / path).read_text(encoding="utf-8") for path in paths},
        published,
    )
    for finding in findings:
        say(format_code_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(f"✓ {len(paths)} Python file(s) follow the coding guidelines.")
