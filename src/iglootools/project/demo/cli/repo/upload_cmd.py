"""The `iglootools repo demo upload` command."""

import tempfile
from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.invocation import project, relative_path
from iglootools.project.demo import output, upload as uploads
from iglootools.projectfacts.metadata import DemoSettings


def upload_cmd(
    ctx: typer.Context,
    run_id: Annotated[
        str | None,
        typer.Option(
            "--run-id",
            help="Upload from this workflow run instead of the newest.",
        ),
    ] = None,
    *,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Download and report; do not upload."),
    ] = False,
    update_readme: Annotated[
        bool,
        typer.Option(
            "--readme/--no-readme",
            help="Point the README's asciicast embed at the new recording.",
        ),
    ] = True,
    commit: Annotated[
        bool,
        typer.Option("--commit/--no-commit", help="Commit the README change."),
    ] = True,
) -> None:
    """
    Download the demo recorded by CI and upload it to asciinema.org.

    Takes the newest successful run of the demo workflow, preferring main, uploads its
    cast, then points the README's embed at the recording and commits that file alone.
    """
    proj = project(ctx)
    settings = proj.demo
    readme = settings.readme
    try:
        readme_was_dirty = (
            update_readme
            and commit
            and uploads.has_uncommitted_changes(readme, proj.root)
        )
        workflow_run = (
            uploads.view_run(run_id)
            if run_id is not None
            else uploads.latest_run(settings)
        )
        say(
            f"Run {workflow_run.run_id}:\n  {workflow_run.created_at}  "
            f"{workflow_run.branch}  {workflow_run.title}",
        )
        with tempfile.TemporaryDirectory() as workdir:
            cast = uploads.download_cast(
                settings,
                workflow_run.run_id,
                Path(workdir),
            )
            say(f"Title: {uploads.cast_title(cast) or '(none)'}")
            if dry_run:
                say(f"[dry-run] Would upload {cast.name} to asciinema.org.")
                return
            printed = uploads.upload(cast)
        say(printed.rstrip("\n"))
    except uploads.DemoError as error:
        warn(output.format_demo_error(error, settings))
        raise typer.Exit(1) from None

    if update_readme:
        _record_in_readme(
            proj.root,
            settings,
            printed,
            workflow_run,
            commit=commit,
            readme_was_dirty=readme_was_dirty,
        )


def _record_in_readme(
    root: Path,
    settings: DemoSettings,
    printed: str,
    workflow_run: uploads.WorkflowRun,
    *,
    commit: bool,
    readme_was_dirty: bool,
) -> None:
    """Point the README's embed at the uploaded recording, and commit it if asked."""
    readme = settings.readme
    shown = relative_path(readme, root)
    url = uploads.recording_url(printed)
    if url is None:
        warn(
            "The upload succeeded, but asciinema's output holds no recording URL, so "
            f"{shown} was left alone. Update its embed by hand.",
        )
        raise typer.Exit(1)
    _repoint_readme(readme, shown, url)
    if not commit:
        say(f"Not committing: `git add {shown}` and commit when ready.")
        return
    if readme_was_dirty:
        warn(
            f"{shown} had uncommitted changes before this run, so it was not "
            "committed: a pathspec commit would take those too. Review the diff and "
            "commit it.",
        )
        raise typer.Exit(1)
    try:
        say(f"Committed {uploads.commit_readme(readme, url, workflow_run, root)}")
    except uploads.DemoError as error:
        warn(output.format_demo_error(error, settings))
        raise typer.Exit(1) from None


def _repoint_readme(readme: Path, shown: Path, url: str) -> None:
    if not readme.exists():
        warn(
            f"{shown} not found, so the embed cannot be updated. The upload succeeded.",
        )
        raise typer.Exit(1)
    result = uploads.apply_embed(readme.read_text(encoding="utf-8"), url)
    if not result.found:
        warn(
            f"No asciicast embed in {shown}; expected a line like\n"
            f"  {uploads.render_embed(url)}\n"
            "The upload succeeded: add or fix that line by hand.",
        )
        raise typer.Exit(1)
    if not result.changed:
        say(f"{shown} already points at this recording.")
        raise typer.Exit(0)
    readme.write_text(result.content, encoding="utf-8")
    say(f"Updated {shown}")
