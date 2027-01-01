"""The `iglootools common plugin project-skills` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.common.plugin import projectskills
from iglootools.common.plugin.cli.app import app
from iglootools.foundation import rules


@app.command("project-skills", epilog=rules_epilog(rules.COPIED_SKILLS))
def project_skills_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when a copy under .claude/ is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Copy the plugin's skills, agents and audit runbooks into .claude/ (in common only).

    Common does not load its own plugin, so its sessions get the plugin's skills and
    agents as project copies: `${CLAUDE_PLUGIN_ROOT}` becomes a path from the
    repository root, and `/iglootools:audit-pr` becomes `/audit-pr`. A copy whose
    source is gone is removed. Files common wrote by hand under .claude/ are kept.
    """
    root = invocation(ctx).root
    if not (root / projectskills.PLUGIN_SKILLS).is_dir():
        warn(
            f"{root / projectskills.PLUGIN_SKILLS} not found. Run it from "
            "iglootools/common, or pass --root.",
        )
        raise typer.Exit(2)
    try:
        copies = projectskills.plan(root, projectskills.plugin_sources(root))
    except projectskills.SkillsError as error:
        warn(_describe_skills_error(error))
        raise typer.Exit(1) from None
    pending = projectskills.changes(root, copies)
    match check, pending.any:
        case _, False:
            say("The copies under .claude/ are up to date with the plugin.")
        case True, True:
            for path in (*pending.written, *pending.removed):
                warn(f"{path} is out of date with the plugin.")
            warn("Run `iglootools common plugin project-skills` to regenerate them.")
            raise typer.Exit(1)
        case False, True:
            projectskills.apply(root, copies, pending)
            for path in pending.written:
                say(f"Wrote {path}.")
            for path in pending.removed:
                say(f"Removed {path}: its source is gone.")


def _describe_skills_error(error: projectskills.SkillsError) -> str:
    match error.kind:
        case projectskills.SkillsErrorKind.LEFTOVER:
            return (
                f"{error.path} would still name {error.detail!r} in its copy, which "
                "nothing in common resolves: teach "
                "iglootools.common.plugin.projectskills to rewrite it."
            )
        case projectskills.SkillsErrorKind.TAKEN:
            return (
                f"{error.path} was written by hand, and the copy of {error.detail} "
                "would replace it: rename one of them."
            )
