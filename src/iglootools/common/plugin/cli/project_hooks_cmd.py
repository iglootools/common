"""The `iglootools common plugin project-hooks` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.common.plugin import hooks
from iglootools.common.plugin.cli.app import app
from iglootools.foundation import rules


@app.command("project-hooks", epilog=rules_epilog(rules.COMMON_OWN_GUIDELINES))
def project_hooks_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when .claude/settings.json is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Wire the plugin's hooks into common's .claude/settings.json (in common only).

    Common does not load its own plugin, so the plugin hooks it uses in its own
    sessions are wired again in .claude/settings.json: the same event, matcher and
    `if`, with each script read from ${CLAUDE_PROJECT_DIR}. Which scripts are wired is
    declared in iglootools.common.plugin.hooks, which must name every script the plugin
    runs. The file's other keys are kept.
    """
    root = invocation(ctx).root
    if not (root / hooks.PLUGIN_HOOKS).exists():
        warn(
            f"{root / hooks.PLUGIN_HOOKS} not found. Run it from iglootools/common, "
            "or pass --root.",
        )
        raise typer.Exit(2)
    try:
        settings = hooks.load_settings(root)
        generated = hooks.build_project_hooks(hooks.load_plugin_hooks(root))
    except hooks.HooksError as error:
        warn(_describe_hooks_error(error))
        raise typer.Exit(1) from None
    wanted = hooks.build_settings(settings, generated)
    match check, wanted == settings:
        case _, True:
            say(f"{hooks.PROJECT_SETTINGS} is up to date with {hooks.PLUGIN_HOOKS}.")
        case True, False:
            warn(
                f"{hooks.PROJECT_SETTINGS} is out of date with {hooks.PLUGIN_HOOKS}. "
                "Run `iglootools common plugin project-hooks` to regenerate it.",
            )
            raise typer.Exit(1)
        case False, False:
            hooks.save_settings(root, wanted)
            say(f"Updated {hooks.PROJECT_SETTINGS} from {hooks.PLUGIN_HOOKS}.")


def _describe_hooks_error(error: hooks.HooksError) -> str:
    match error.kind:
        case hooks.HooksErrorKind.UNREADABLE:
            return f"{error.path}: {error.detail}."
        case hooks.HooksErrorKind.NOT_A_SCRIPT:
            return f"{error.path}: {error.detail}; only a script can be wired."
        case hooks.HooksErrorKind.UNDECLARED_SCRIPT:
            return (
                f"{error.path} runs {error.detail}, which "
                "iglootools.common.plugin.hooks.WIRED_IN_PROJECT does not name: add "
                "it, saying whether common wires it in its own sessions."
            )
