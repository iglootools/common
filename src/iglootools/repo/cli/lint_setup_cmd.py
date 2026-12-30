"""The `iglootools repo lint-setup` command."""

from typing import Annotated

import typer

from iglootools import rules
from iglootools.cliwiring.console import Mark, marked, say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.projectsetup import cliwiring as setup_wiring
from iglootools.repo.cli.app import app


@app.command("lint-setup", epilog=rules_epilog(rules.LINT_SETUP))
def lint_setup_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, setup_wiring.FIX_OPTION] = False,
    dry_run: Annotated[bool, setup_wiring.FIX_DRY_RUN_OPTION] = False,
) -> None:
    """
    Fail when the project's own files break a rule of the project-setup guidelines.

    Reads mise.toml and its file tasks, pyproject.toml, .gitignore, renovate.json and
    .claude/settings.json: the task families, one-command tasks, tools run through
    uv, the Python version settings, ty and ruff, the build pins, the ignored
    files, the shared Renovate presets and the plugins. Silence a finding with a
    comment giving the reason: `# iglootools: ignore=<rule> <reason>`. Runs offline,
    as the `lint-setup` task it is named after does in `lint`.

    With --fix, first makes every change with one right result, keeping the files'
    comments, then fails on what is left, saying why each needs a person.
    """
    setup_wiring.require_fix_or_exit(fix=fix, dry_run=dry_run)
    ensure(ctx, (requirements.GIT,))
    findings, lines = setup_wiring.check_or_fix(
        invocation(ctx).root,
        fix=fix,
        dry_run=dry_run,
    )
    for line in lines:
        say(line)
    if findings:
        raise typer.Exit(1)
    say(marked(Mark.OK, "The project follows the project-setup guidelines."))
