"""The `iglootools repo demo record` command."""

import os
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.invocation import project, relative_path, tool_settings
from iglootools.project.cliwiring import run_own_commands
from iglootools.project.demo import record as recording
from iglootools.projectfacts.declared import DEMO


def record_cmd(
    ctx: typer.Context,
    title: Annotated[
        str | None,
        typer.Option("--title", help="Cast title (default: <name> v<version> demo)."),
    ] = None,
) -> None:
    """
    Record the scripted demo (demo/demo.sh by default) as an asciinema cast.

    Runs in the project's environment, whose installed version names the cast. The
    project's own commands under tool.iglootools.commands.demo run first, and nothing is
    recorded when one fails: a check that what the demo calls is there. Publish a
    CI recording afterwards with `iglootools repo demo publish`.
    """
    proj = project(ctx)
    settings = proj.demo
    shown = relative_path(settings.recording, proj.root)
    cast_title = title or recording.title(
        proj.name,
        recording.installed_version(proj.name),
    )
    if not settings.script.exists():
        warn(
            f"{relative_path(settings.script, proj.root)} not found: "
            "nothing to record.",
        )
        raise typer.Exit(1)
    if not run_own_commands(proj.root, tool_settings(ctx).commands_of(DEMO)):
        raise typer.Exit(1)
    say(f"Recording {shown} ({cast_title})")
    try:
        status = recording.record(
            recording.recording_command(settings, cast_title),
            recording.recording_environment(os.environ),
            proj.root,
        )
    except FileNotFoundError:
        warn('asciinema not found. Pin it in mise.toml: "aqua:asciinema/asciinema".')
        raise typer.Exit(1) from None
    if status != 0:
        warn(f"The recording failed: the demo exited with status {status}.")
        raise typer.Exit(1)
    say(f"Done: {shown}")
