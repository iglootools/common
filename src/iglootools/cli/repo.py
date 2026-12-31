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

import typer

from iglootools.checkouts.cli.repo import prune_branches_cmd, status_cmd, sync_cmd
from iglootools.checks.cli import (
    checks_cmd,
    family_cmds as checks_cli,
    mise_tasks_cmd,
    preflight_quick_cmd,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.foundation import rules
from iglootools.pins.cli.repo import lint_common_pins_cmd
from iglootools.project import cliwiring as project_wiring
from iglootools.project.cli.repo import lock_cmd, run_cmd
from iglootools.pullrequests.cli.repo import (
    merge_when_green_cmd,
    renovate_cmd,
    renovate_dry_run_cmd,
    ship_cmd,
    watch_ci_cmd,
)
from iglootools.repo.cli import adopt_common_cmd, lint_commits_cmd, lint_setup_cmd
from iglootools.standards.cli.repo import github_settings_cmd

app = typer.Typer(
    help="Work on the repository at --root, as workspace does on every one.",
    no_args_is_help=True,
)

app.command(
    "run",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS),
)(run_cmd.build)
app.command(
    "preflight",
    epilog=rules_epilog(
        rules.RUN_THE_CHECKS,
        rules.PREFLIGHT_BEFORE_REVIEW,
        rules.TEST_RUNTIMES,
    ),
)(checks_cli.preflight)
app.command("lint", epilog=rules_epilog(rules.RUN_THE_CHECKS))(checks_cli.lint)
app.command("fmt", epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.GATE_FORMATTING))(
    checks_cli.fmt,
)
app.command("gen", epilog=rules_epilog(rules.RUN_THE_CHECKS))(checks_cli.gen)
app.command("lock", epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.REGENERATE_LOCKS))(
    checks_cli.lock,
)
app.command("test", epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.TEST_RUNTIMES))(
    checks_cli.run_tests,
)
app.command("mise-tasks", epilog=rules_epilog(rules.MISE_TASKS))(
    mise_tasks_cmd.mise_tasks,
)
app.command("checks", epilog=rules_epilog(rules.RUN_THE_CHECKS))(checks_cmd.checks_cmd)
app.command(
    "preflight-quick",
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.CHECK_EACH_COMMIT),
)(preflight_quick_cmd.preflight_quick_cmd)
app.command("adopt-common", epilog=rules_epilog(rules.ADOPT_COMMON))(
    adopt_common_cmd.adopt_common_cmd,
)
app.command("lint-common-pins", epilog=rules_epilog(rules.COMMON_PINS))(
    lint_common_pins_cmd.lint_common_pins_cmd,
)
app.command("lint-setup", epilog=rules_epilog(rules.LINT_SETUP))(
    lint_setup_cmd.lint_setup_cmd,
)
app.command("lint-commits", epilog=rules_epilog(rules.LINT_COMMITS))(
    lint_commits_cmd.lint_commits_cmd,
)
app.command("lock-mise", hidden=True, context_settings=project_wiring.EXTRA_ARGS)(
    lock_cmd.lock_mise_cmd,
)
app.command("lock-uv", hidden=True, context_settings=project_wiring.EXTRA_ARGS)(
    lock_cmd.lock_uv_cmd,
)
app.command("lock-build", hidden=True, context_settings=project_wiring.EXTRA_ARGS)(
    lock_cmd.lock_build_cmd,
)
app.command("lock-build-check", hidden=True)(lock_cmd.lock_build_check_cmd)
app.command("lock-pnpm", hidden=True, context_settings=project_wiring.EXTRA_ARGS)(
    lock_cmd.lock_pnpm_cmd,
)
app.command("sync", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))(sync_cmd.sync_cmd)
app.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))(
    status_cmd.status_cmd,
)
app.command(
    "renovate",
    epilog=rules_epilog(rules.DEPENDENCY_AUTOMATION, rules.WORK_ACROSS_PROJECTS),
)(renovate_cmd.renovate_cmd)
app.command("renovate-dry-run", epilog=rules_epilog(rules.VALIDATE_RENOVATE))(
    renovate_dry_run_cmd.renovate_dry_run_cmd,
)
app.command("github-settings", epilog=rules_epilog(rules.GITHUB_SETTINGS))(
    github_settings_cmd.github_settings_cmd,
)
app.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))(
    prune_branches_cmd.prune_branches_cmd,
)
app.command("watch-ci", epilog=rules_epilog(rules.WATCH_THE_CHECKS))(
    watch_ci_cmd.watch_ci_cmd,
)
app.command(
    "merge-when-green",
    epilog=rules_epilog(rules.MERGE_WHEN_GREEN, rules.MERGE_COMMIT),
)(merge_when_green_cmd.merge_when_green)
app.command(
    "ship",
    epilog=rules_epilog(rules.MERGE_WHEN_GREEN, rules.REBASE_BEFORE_REVIEW),
)(ship_cmd.ship_cmd)
