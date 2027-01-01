"""
The `iglootools repo github-workflows` commands: check, write and run workflows.

`lint` checks the project's workflow files, and `generate` writes those generated from
common's templates; `checkout-release` and `link-report` are steps the workflows run, in
a release's jobs and in the shared link checker, and `retry-scheduled` the one the
shared retry workflow runs.
"""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.standards.githubworkflows.cli import (
    checkout_release_cmd as checkout_release_cmd,
    link_report_cmd as link_report_cmd,
    retry_scheduled_cmd as retry_scheduled_cmd,
    generate_cmd as generate_cmd,
    lint_cmd as lint_cmd,
)
from iglootools.standards.githubworkflows.cli.app import app

__all__ = ["app"]
