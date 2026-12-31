"""Set the workspace's own toolchain up, and say what that did."""

from dataclasses import replace
from pathlib import Path

from iglootools.checkouts import (
    output as checkouts_output,
    setup as workspace_setup,
    toolchain,
)
from iglootools.cliwiring.console import Mark, marked, say, spinning, warn
from iglootools.cliwiring.invocation import tool_runner
from iglootools.foundation.versions import Version
from iglootools.services.github.client import GitHub, GitHubError


def set_up_workspace(
    workspace: Path,
    github: GitHub,
    *,
    version: Version | None,
    dry_run: bool,
) -> workspace_setup.SetupResult:
    """Put the workspace's iglootools on release *version*; the newest if None."""
    with spinning("Setting up the workspace's own iglootools"):
        try:
            found = (
                toolchain.recommended(github)
                if version is None
                else toolchain.at_release(github, version)
            )
        except (GitHubError, toolchain.ToolchainError) as error:
            return workspace_setup.SetupResult(problems=[error])
        steps = workspace_setup.plan_set_up(
            workspace_setup.read_setup_state(workspace),
            found,
        )
        if dry_run:
            return workspace_setup.SetupResult(steps, release=found.version)
        result = workspace_setup.set_up(
            workspace,
            steps,
            run=tool_runner(),
        )
        return replace(result, release=found.version)


def print_setup(
    setup: workspace_setup.SetupResult,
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
                    checkouts_output.format_setup_step(step, dry_run=dry_run),
                    indent=1,
                ),
            )
        for problem in setup.problems:
            warn(
                marked(
                    Mark.FAILED,
                    checkouts_output.format_setup_problem(problem),
                    indent=1,
                ),
            )
