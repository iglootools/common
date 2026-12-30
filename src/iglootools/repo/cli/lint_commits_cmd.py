"""The `iglootools repo lint-commits` command, and how it words a finding."""

from pathlib import Path
from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import Mark, marked, say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation, tool_settings
from iglootools.git import commitlint, local
from iglootools.git.local import GitStepError
from iglootools.kebab import kebab
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.repo.cli.app import app

SHORT_SHA = 12
"""How many characters of a commit's hash name it in a finding."""

_COMMIT_MESSAGES = {
    commitlint.CommitRule.CONVENTIONAL_COMMIT: (
        "is no Conventional Commit: start it with a type git.md lists, as in"
        " `feat: ...` or `fix(scope): ...`"
    ),
    commitlint.CommitRule.UNFOLDED_FIXUP: (
        "is a fixup left unfolded: fold it into the commit it corrects"
        " (`git rebase -i --autosquash`)"
    ),
    commitlint.CommitRule.DOCS_PUBLISHED: (
        "changes what the project publishes to its users as `docs:`, which releases"
        " nothing: type it `feat:` for new content or `fix:` for a correction"
    ),
    commitlint.CommitRule.BREAKING_BEFORE_1: (
        "marks itself breaking before 1.0.0: drop the `!` and the `BREAKING CHANGE:`"
        " footer, and say what broke in the body"
    ),
    commitlint.CommitRule.SUBJECT_LENGTH: (
        f"is longer than {commitlint.SUBJECT_MAX_LENGTH} characters: say it in fewer"
        " words, and move the detail to the body"
    ),
    commitlint.CommitRule.SUBJECT_PERIOD: "ends with a period: drop it",
}


def format_commit_finding(finding: commitlint.CommitFinding) -> str:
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


@app.command("lint-commits", epilog=rules_epilog(rules.LINT_COMMITS))
def lint_commits_cmd(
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
    subject must be a Conventional Commit of a type git.md lists, no fixup may be left
    unfolded, before the project releases 1.0.0 no commit may mark itself breaking, and
    no `docs:` commit may change a file --published names.
    Passes with a note when the base is not in the checkout, as in a shallow clone.
    Runs offline, as the `lint-commits` task it is named after does in `lint`.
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
        f"--format={commitlint.LOG_FORMAT}",
        f"{start}..HEAD",
    )
    commits = commitlint.parse_log(log)
    tags = local.git(root, "tag", "--merged", "HEAD").split()
    findings = commitlint.check_commits(
        commits,
        stable=commitlint.is_stable(tags),
        published=[*tool_settings(ctx).published, *(published or [])],
    )
    for finding in findings:
        say(format_commit_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(marked(Mark.OK, f"{len(commits)} commit(s) follow the git guidelines."))
