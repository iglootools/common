"""
The `iglootools repo` commands: work on the repository checked out at --root.

Each is the one-repository form of a workspace command, on the same core and options:
`repo adopt-common` of `workspace adopt-common`, `repo sync` of `workspace sync`, and
likewise status, renovate, run, prune-branches and github-settings. The workspace
commands run them on every repository of the organization at once. `merge-when-green`
has no workspace form: it merges one pull request, then tidies this checkout; nor have
`watch-ci`, which waits for the checks of one pull request, `ship`, which takes the
commits checked out all the way to that merge, `lint-commits`, which checks the branch
checked out, and `renovate-dry-run`, which previews the configuration in this checkout.
"""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.repo.cli import (
    composed as composed,
    preflight_quick_cmd as preflight_quick_cmd,
    adopt_common_cmd as adopt_common_cmd,
    lint_common_pins_cmd as lint_common_pins_cmd,
    lint_setup_cmd as lint_setup_cmd,
    lint_commits_cmd as lint_commits_cmd,
    lock_cmd as lock_cmd,
    sync_cmd as sync_cmd,
    status_cmd as status_cmd,
    renovate_cmd as renovate_cmd,
    renovate_dry_run_cmd as renovate_dry_run_cmd,
    github_settings_cmd as github_settings_cmd,
    prune_branches_cmd as prune_branches_cmd,
    watch_ci_cmd as watch_ci_cmd,
    merge_when_green_cmd as merge_when_green_cmd,
    ship_cmd as ship_cmd,
)
from iglootools.repo.cli.app import app

__all__ = ["app"]
