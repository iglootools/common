"""Set the workspace's own toolchain up, and say what that did."""

import os
from dataclasses import replace
from pathlib import Path

from iglootools import process
from iglootools.cliwiring import (
    Mark,
    marked,
    say,
    spinning,
    warn,
)
from iglootools.github.client import GitHub, GitHubError
from iglootools.versions import Version
from iglootools.workspace import output, toolchain


def set_up_workspace(
    workspace: Path,
    github: GitHub,
    *,
    version: Version | None,
    dry_run: bool,
) -> toolchain.SetupResult:
    """Put the workspace's iglootools on release *version*; the newest if None."""
    with spinning("Setting up the workspace's own iglootools"):
        try:
            found = (
                toolchain.recommended(github)
                if version is None
                else toolchain.at_release(github, version)
            )
        except (GitHubError, toolchain.ToolchainError) as error:
            return toolchain.SetupResult(problems=[error])
        steps = toolchain.plan_set_up(toolchain.read_setup_state(workspace), found)
        if dry_run:
            return toolchain.SetupResult(steps, release=found.version)
        result = toolchain.set_up(
            workspace,
            steps,
            run=process.captured(process.child_environment(os.environ)),
        )
        return replace(result, release=found.version)


def print_setup(
    setup: toolchain.SetupResult,
    *,
    dry_run: bool,
    verbose: bool = True,
) -> None:
    """
    Print what setting the workspace up did, under a `workspace:` header.

    Unless *verbose*, only its problems: what went well is left out.
    """
    done = setup.done if verbose else []
    if done or setup.problems:
        say(f"{'[dry-run] ' if dry_run else ''}workspace:")
        for step in done:
            say(
                marked(
                    Mark.OK,
                    output.format_setup_step(step, dry_run=dry_run),
                    indent=1,
                ),
            )
        for problem in setup.problems:
            warn(marked(Mark.FAILED, output.format_setup_problem(problem), indent=1))
