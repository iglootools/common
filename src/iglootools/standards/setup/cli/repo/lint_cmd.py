"""The `iglootools repo setup lint` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import Mark, marked, say
from iglootools.cliwiring.invocation import invocation
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.standards.setup.cli import setupcheck


def lint_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, setupcheck.FIX_OPTION] = False,
    dry_run: Annotated[bool, setupcheck.FIX_DRY_RUN_OPTION] = False,
) -> None:
    """
    Fail when the project's own files break a rule of the project-setup guidelines.

    Reads mise.toml and its file tasks, pyproject.toml, tests/conftest.py, .gitignore,
    renovate.json, .github/dependabot.yml, .claude/settings.json and the editor's
    .vscode and .devcontainer files: among others, the task families, one-command tasks,
    tools run through uv, the Python version settings, ty and ruff, the build pins, the
    ignored files, the shared Renovate presets and the plugins. Silence a finding with a
    comment giving the reason: `# iglootools: ignore=<rule> <reason>`. Runs offline, as
    the `lint-setup` check of `iglootools repo checks lint`.

    With --fix, first makes every change with one right result, keeping the files'
    comments, then fails on what is left, saying why each needs a person.
    """
    setupcheck.require_fix_or_exit(fix=fix, dry_run=dry_run)
    ensure(ctx, (requirements.GIT,))
    findings, lines = setupcheck.check_or_fix(
        invocation(ctx).root,
        fix=fix,
        dry_run=dry_run,
    )
    for line in lines:
        say(line)
    if findings:
        raise typer.Exit(1)
    say(marked(Mark.OK, "The project follows the project-setup guidelines."))
