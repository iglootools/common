"""The `iglootools repo docs tasks` command."""

import typer

from iglootools.cliwiring.console import warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.foundation import rules
from iglootools.foundation.process import capture
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.standards.docs import taskdocs
from iglootools.standards.docs.cli.app import app
from iglootools.standards.docs.cliwiring import (
    CHECK_OPTION,
    describe_section_error,
    write_or_check,
)
from iglootools.standards.docs.sections import SectionError, splice


@app.command("tasks", epilog=rules_epilog(rules.TASK_REFERENCE))
def task_reference(
    ctx: typer.Context,
    *,
    check: CHECK_OPTION = False,
) -> None:
    """
    Regenerate the task reference in docs/building-and-testing.md from mise.toml.

    One row per task the project defines, with its description, read from `mise tasks
    --json`: hidden tasks, and those of the global config, of the directories above and
    of mise.local.toml are left out. Fails on a task with no description, which the
    reference could not describe.
    """
    ensure(ctx, (requirements.MISE,))
    root = invocation(ctx).root
    path = root / taskdocs.TASK_DOCUMENT
    if not path.exists():
        warn(f"{taskdocs.TASK_DOCUMENT} not found under {root}.")
        raise typer.Exit(1)
    listed = capture(["mise", "tasks", "--json"], root)
    if listed.returncode != 0:
        warn(f"mise tasks --json failed: {listed.stderr.strip()}")
        raise typer.Exit(1)
    rows = taskdocs.project_tasks(listed.stdout, root)
    if missing := taskdocs.undescribed(rows):
        warn(
            f"These tasks have no description for the reference: {', '.join(missing)}."
            " Give each a `description` in mise.toml (`#MISE description=` in a file"
            " task).",
        )
        raise typer.Exit(1)
    document = path.read_text(encoding="utf-8")
    try:
        wanted = splice(
            document,
            taskdocs.format_table(rows),
            begin_marker=taskdocs.BEGIN_MARKER,
            end_marker=taskdocs.END_MARKER,
        )
    except SectionError as error:
        warn(describe_section_error(error, taskdocs.TASK_DOCUMENT, "task reference"))
        raise typer.Exit(1) from None
    write_or_check(
        path,
        document,
        wanted,
        name="task reference",
        command="iglootools repo docs tasks",
        check=check,
        shown=taskdocs.TASK_DOCUMENT,
    )
