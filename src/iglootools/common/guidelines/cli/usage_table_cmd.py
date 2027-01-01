"""The `iglootools common guidelines usage-table` command."""

import typer
from typer.core import TyperArgument, TyperCommand, TyperGroup

from iglootools.cliwiring.console import warn
from iglootools.cliwiring.epilog import parse_rules_epilog, rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.common.guidelines import (
    usage,
)
from iglootools.common.guidelines.cli.app import app
from iglootools.common.guidelines.cli.sections import Section, regenerate_section
from iglootools.foundation import rules
from iglootools.standards.docs.cliwiring import (
    CHECK_OPTION,
)


@app.command("usage-table", epilog=rules_epilog(rules.SHARED_COMMAND))
def usage_table_cmd(
    ctx: typer.Context,
    *,
    check: CHECK_OPTION = False,
) -> None:
    """
    Regenerate the command table in guidelines/iglootools-usage.md (in common only).

    One row per command, with its arguments and the first paragraph of its help, made
    from the command line itself, so the table cannot drift from `--help`.
    """
    try:
        table = usage.format_table(command_rows(ctx.find_root().command))
    except usage.RulesMissingError as error:
        warn(
            "Each command's help must name the rules it applies, with "
            f"epilog=rules_epilog(...); these name none: {', '.join(error.commands)}.",
        )
        raise typer.Exit(1) from None
    regenerate_section(
        invocation(ctx).root,
        usage.USAGE_DOCUMENT,
        table,
        Section(
            "command table",
            "iglootools common guidelines usage-table",
            usage.BEGIN_MARKER,
            usage.END_MARKER,
        ),
        check=check,
    )


def command_rows(
    command: object,
    words: tuple[str, ...] = (),
) -> list[usage.CommandRow]:
    """
    Return a row for every visible command under *command*, a Typer group or command.

    *words* is the path that leads to *command*. Raises TypeError for anything Typer
    did not build, which the table could not describe.
    """
    match command:
        case TyperGroup():
            return [
                row
                for name, sub in sorted(command.commands.items())
                if not sub.hidden
                for row in command_rows(sub, (*words, name))
            ]
        case TyperCommand():
            arguments = tuple(
                f"<{param.name}>" if param.required else f"[<{param.name}>]"
                for param in command.params
                if isinstance(param, TyperArgument)
            )
            return [
                usage.CommandRow(
                    (*words, *arguments),
                    usage.summary_of(command.help or ""),
                    parse_rules_epilog(command.epilog or ""),
                ),
            ]
        case _:
            message = f"not a Typer command: {command!r}"
            raise TypeError(message)
