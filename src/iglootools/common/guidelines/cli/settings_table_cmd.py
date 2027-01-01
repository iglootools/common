"""The `iglootools common guidelines settings-table` command."""

import typer

from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.common.guidelines import (
    settingstable,
)
from iglootools.common.guidelines.cli.app import app
from iglootools.common.guidelines.cli.sections import Section, regenerate_section
from iglootools.foundation import rules
from iglootools.projectfacts import declared
from iglootools.standards.docs.cliwiring import (
    CHECK_OPTION,
)


@app.command("settings-table", epilog=rules_epilog(rules.SETTINGS))
def settings_table_cmd(
    ctx: typer.Context,
    *,
    check: CHECK_OPTION = False,
) -> None:
    """
    Regenerate the settings table in iglootools-cli.md (in common only).

    One row per tool.iglootools key, from the list the commands refuse any other key
    against, so the table names every setting a project can write.
    """
    regenerate_section(
        invocation(ctx).root,
        settingstable.SETTINGS_DOCUMENT,
        settingstable.format_table(declared.SETTINGS),
        Section(
            "settings table",
            "iglootools common guidelines settings-table",
            settingstable.BEGIN_MARKER,
            settingstable.END_MARKER,
        ),
        check=check,
    )
