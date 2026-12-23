"""The `iglootools workspace` commands: work on every project of the organization."""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.workspace.cli import (
    init_cmd as init_cmd,
    clone_cmd as clone_cmd,
    sync_cmd as sync_cmd,
    prune_branches_cmd as prune_branches_cmd,
    status_cmd as status_cmd,
    run_cmd as run_cmd,
    lint_common_pins_cmd as lint_common_pins_cmd,
    lint_setup_cmd as lint_setup_cmd,
    checks_cmd as checks_cmd,
    renovate_cmd as renovate_cmd,
    adopt_common_cmd as adopt_common_cmd,
    github_settings_cmd as github_settings_cmd,
)
from iglootools.workspace.cli.app import app

__all__ = ["app"]
