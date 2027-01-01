"""The `iglootools repo github-workflows checkout-release` command."""

from pathlib import Path
from typing import Annotated

import typer

from iglootools.cliwiring.console import say
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.foundation import rules
from iglootools.preflight import requirements
from iglootools.preflight.cliwiring import ensure
from iglootools.standards.githubworkflows import releasetag
from iglootools.standards.githubworkflows.actions import (
    AnnotationLevel,
    append_outputs,
)
from iglootools.standards.githubworkflows.cli.annotations import annotate
from iglootools.standards.githubworkflows.cli.app import app

GITHUB_OUTPUT_OPTION = typer.Option(
    "--github-output",
    envvar="GITHUB_OUTPUT",
    help="Step output file to append to; default: $GITHUB_OUTPUT.",
)


def _outputs(path: Path | None, values: dict[str, str]) -> None:
    if path is not None:
        append_outputs(path, values)


@app.command(
    "checkout-release",
    epilog=rules_epilog(rules.CHECK_OUT_RELEASE, rules.BUILD_FROM_TAG),
)
def checkout_release_cmd(
    ctx: typer.Context,
    tag: Annotated[
        str,
        typer.Option(
            help="Release tag to check out, such as v1.2.0; empty: the v* tag on HEAD.",
        ),
    ] = "",
    event: Annotated[
        str,
        typer.Option(
            envvar="GITHUB_EVENT_NAME",
            help="Event that started the run; default: $GITHUB_EVENT_NAME.",
        ),
    ] = "",
    github_output: Annotated[Path | None, GITHUB_OUTPUT_OPTION] = None,
    *,
    allow_untagged: Annotated[
        bool,
        typer.Option(
            "--allow-untagged",
            help="Build HEAD when there is no tag, rather than failing.",
        ),
    ] = False,
) -> None:
    """
    Check out the release a workflow run builds: the tag asked for, or the one on HEAD.

    For the jobs a release starts (publish, demo, a site deploy), right after
    actions/checkout. With no tag anywhere, a workflow_run sets the `skip` output, since
    the release run released nothing; any other run fails, unless --allow-untagged.
    Refuses a tag not shaped v<digit>… or that the repository does not have. Sets the
    `skip` and `tag` step outputs.
    """
    ensure(ctx, (requirements.GIT,))
    root = invocation(ctx).root
    plan = releasetag.plan_checkout(
        requested=tag,
        head_tag=releasetag.head_release_tag(root),
        event=event,
        allow_untagged=allow_untagged,
    )
    head = releasetag.short_head(root)
    match plan.action:
        case releasetag.CheckoutAction.SKIP:
            annotate(
                AnnotationLevel.NOTICE,
                f"{head} carries no v* tag, so the release run did not release. "
                "Nothing to do.",
            )
            _outputs(github_output, {"skip": "true", "tag": ""})
        case releasetag.CheckoutAction.USE_HEAD:
            annotate(
                AnnotationLevel.NOTICE,
                f"{head} carries no v* tag; building the branch head as dispatched.",
            )
            _outputs(github_output, {"skip": "false", "tag": ""})
        case releasetag.CheckoutAction.REFUSE:
            annotate(
                AnnotationLevel.ERROR,
                f"{head} carries no v* tag. "
                "Dispatch with -f tag=vX.Y.Z, or --ref vX.Y.Z.",
            )
            raise typer.Exit(1)
        case releasetag.CheckoutAction.CHECKOUT:
            _checkout_release(root, plan.tag)
            _outputs(github_output, {"skip": "false", "tag": plan.tag})


def _checkout_release(root: Path, tag: str) -> None:
    if not releasetag.is_release_tag(root, tag):
        annotate(
            AnnotationLevel.ERROR,
            f"{tag} is not a release tag of this repository.",
        )
        raise typer.Exit(1)
    try:
        releasetag.checkout_tag(root, tag)
    except releasetag.CheckoutError as error:
        annotate(AnnotationLevel.ERROR, f"Could not check out {tag}: {error.detail}")
        raise typer.Exit(1) from None
    say(f"Checked out {tag} ({releasetag.short_head(root)}).")
