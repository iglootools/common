"""The `iglootools repo demo publish` command."""

import time
from typing import Annotated

import typer

from iglootools.cliwiring.console import Mark, marked, say, spinning, warn
from iglootools.cliwiring.invocation import project
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.project.demo import output, publish
from iglootools.project.demo.cli import publishing
from iglootools.project.demo.upload import DemoError
from iglootools.services.github.client import GitHubError
from iglootools.services.github.cliwiring.session import github_session
from iglootools.tools.git.local import GitStepError
from iglootools.tools.git.output import format_git_step_error


def publish_cmd(
    ctx: typer.Context,
    *,
    no_merge: Annotated[bool, publishing.NO_MERGE_OPTION] = False,
    dry_run: Annotated[bool, publishing.DRY_RUN_OPTION] = False,
) -> None:
    """
    Publish the latest release's demo, and link the README to it.

    Takes the recording the demo workflow kept of the latest release, or runs the
    workflow on that release when none is left, and uploads it to asciinema.org. Then
    opens a pull request that points the README's embed at it, from a temporary
    worktree, merges it once every check has passed, and fast-forwards the checkout's
    default branch where that is safe. Does nothing when the README already shows the
    release's demo. Safe to run again: it picks up from the run, branch or pull request
    an earlier one left, without uploading twice.
    """
    ensure(ctx, requirements.DEMO)
    proj = project(ctx)
    repository, github = github_session(ctx, None)
    try:
        with spinning("Looking for the latest release's demo"):
            plan = publish.plan_publishing(proj, github, repository)
        if dry_run:
            for line in output.format_publish_preview(plan, merge_it=not no_merge):
                say(f"[dry-run] {line}")
            return
        result = publish.publish(
            proj,
            github,
            repository,
            plan,
            merge_it=not no_merge,
            report=lambda event: say(output.format_publish_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
        )
    except DemoError as error:
        warn(marked(Mark.FAILED, output.format_demo_error(error, proj.demo)))
        raise typer.Exit(1) from None
    except GitHubError as error:
        warn(marked(Mark.FAILED, error.detail))
        raise typer.Exit(1) from None
    except GitStepError as error:
        warn(marked(Mark.FAILED, format_git_step_error(error)))
        raise typer.Exit(1) from None
    where = f"#{result.pull_number}" if result.pull_number is not None else ""
    said = f"{repository.slug}{where}: {output.format_publish_result(result)}."
    if not result.succeeded:
        warn(marked(Mark.FAILED, said))
        raise typer.Exit(1)
    say(marked(Mark.OK, said))
