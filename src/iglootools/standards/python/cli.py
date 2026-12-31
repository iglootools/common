"""The `iglootools repo checks lint python` command."""

from pathlib import Path

import typer

from iglootools.cliwiring.console import say
from iglootools.cliwiring.invocation import project
from iglootools.foundation.kebab import kebab
from iglootools.standards.python import codelint, declaredimports
from iglootools.tools.git.local import git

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
