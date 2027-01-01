"""The `iglootools repo commits lint` command, and how it words a finding."""

from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import Mark, marked, say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, tool_settings
from iglootools.foundation import rules
from iglootools.foundation.kebab import kebab
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.standards.commits import lint
from iglootools.tools.git import commitlog, local
from iglootools.tools.git.local import GitStepError

app = typer.Typer(help="Check the branch's commits.", no_args_is_help=True)

SHORT_SHA = 12
"""How many characters of a commit's hash name it in a finding."""

_COMMIT_MESSAGES = {
    lint.CommitRule.CONVENTIONAL_COMMIT: (
        "is no Conventional Commit: start it with a type git.md lists, as in"
        " `feat: ...` or `fix(scope): ...`"
    ),
    lint.CommitRule.UNFOLDED_FIXUP: (
        "is a fixup left unfolded: fold it into the commit it corrects"
        " (`git rebase -i --autosquash`)"
    ),
    lint.CommitRule.DOCS_PUBLISHED: (
        "changes what the project publishes to its users as `docs:`, which releases"
        " nothing: type it `feat:` for new content or `fix:` for a correction"
    ),
    lint.CommitRule.BREAKING_BEFORE_1: (
        "marks itself breaking before 1.0.0: drop the `!` and the `BREAKING CHANGE:`"
        " footer, and say what broke in the body"
    ),
    lint.CommitRule.SUBJECT_LENGTH: (
        f"is longer than {lint.SUBJECT_MAX_LENGTH} characters: say it in fewer"
        " words, and move the detail to the body"
    ),
    lint.CommitRule.SUBJECT_PERIOD: "ends with a period: drop it",
}


def format_commit_finding(finding: lint.CommitFinding) -> str:
    """Return the line reporting *finding*, as `sha: subject message [rule]`."""
    return (
        f"{finding.sha[:SHORT_SHA]}: {finding.subject!r}"
        f" {_COMMIT_MESSAGES[finding.rule]} [{kebab(finding.rule)}]"
    )


def _base(root: Path, base: str | None) -> str | None:
    """Return where the branch left *base*, by default origin's default branch."""
    if base is None:
        try:
            base = local.git(root, "rev-parse", "--abbrev-ref", "origin/HEAD").strip()
        except GitStepError:
            base = "origin/main"
    try:
        return local.git(root, "merge-base", base, "HEAD").strip()
    except GitStepError:
        return None


@app.command("lint", epilog=rules_epilog(rules.LINT_COMMITS))
def lint_cmd(
    ctx: typer.Context,
    *,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            metavar="REF",
            help="Check the commits since the branch left REF, by default origin's"
            " default branch.",
        ),
    ] = None,
    published: Annotated[
        list[str] | None,
        typer.Option(
            "--published",
            metavar="GLOB",
            help="Treat the files matching GLOB, relative to the project root, as what"
            " the project publishes to its users, such as a website's pages"
            " (`content/**`): a `docs:` commit changing one fails. Repeat for several;"
            " tool.iglootools.git.published lists the project's own.",
        ),
    ] = None,
) -> None:
    """
    Fail when a commit of the branch breaks a rule of git.md for its message.

    Reads the commits since the branch left the default branch, merges left out: each
    subject must be a Conventional Commit of a type git.md lists, of 72 characters at
    most and with no closing period, no fixup may be left unfolded, before the project
    releases 1.0.0 no commit may mark itself breaking, and no `docs:` commit may change
    a file --published names. Passes with a note when the base is not in the checkout,
    as in a shallow clone. Runs offline, as the `lint-commits` check of `iglootools repo
    checks lint`.
    """
    ensure(ctx, (requirements.GIT,))
    root = invocation(ctx).root
    start = _base(root, base)
    if start is None:
        say(f"No {base or 'origin/HEAD'} in this checkout, so no commits to check.")
        return
    log = local.git(
        root,
        "log",
        "--no-merges",
        "--name-only",
        f"--format={commitlog.LOG_FORMAT}",
        f"{start}..HEAD",
    )
    commits = commitlog.parse_log(log)
    tags = local.git(root, "tag", "--merged", "HEAD").split()
    findings = lint.check_commits(
        commits,
        stable=lint.is_stable(tags),
        published=[*tool_settings(ctx).published, *(published or [])],
    )
    for finding in findings:
        say(format_commit_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(marked(Mark.OK, f"{len(commits)} commit(s) follow the git guidelines."))
