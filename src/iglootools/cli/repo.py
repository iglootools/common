"""
The `iglootools repo` commands: work on the repository checked out at --root.

A command here is the one-repository form of the workspace command of the same name, on
the same core and options: `repo checkouts sync` of `workspace checkouts sync`. Those
with no workspace form are listed, with why, in tests/test_command_scopes.py.
"""

import typer

from iglootools.adoption.cli.repo import adopt_common_cmd
from iglootools.checkouts.cli.repo import prune_branches_cmd, status_cmd, sync_cmd
from iglootools.cli import python
from iglootools.cli.grouping import add_group
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.foundation import rules
from iglootools.pins.cli.repo import lint_common_pins_cmd
from iglootools.project import cliwiring as project_wiring
from iglootools.project.clean import cli as clean_cli
from iglootools.project.cli.repo import lock_cmd, lock_mise_check_cmd, run_cmd
from iglootools.project.demo import cli as demo_cli
from iglootools.pullrequests.cli.repo import (
    merge_when_green_cmd,
    renovate_cmd,
    renovate_dry_run_cmd,
    ship_cmd,
    watch_ci_cmd,
)
from iglootools.standards.cli.repo import (
    checks_cmd,
    family_cmds,
    github_settings_cmd,
    lint_commits_cmd,
    lint_setup_cmd,
    mise_tasks_cmd,
)
from iglootools.standards.docs import cli as docs_cli
from iglootools.standards.shell import cli as shell_cli
from iglootools.standards.workflows import cli as workflows_cli

app = typer.Typer(
    help="Work on the repository at --root, as workspace does on every one.",
    no_args_is_help=True,
)

checkouts = add_group(app, "checkouts", "Keep this checkout in line with GitHub.")
checkouts.command("sync", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))(
    sync_cmd.sync_cmd,
)
checkouts.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))(
    status_cmd.status_cmd,
)
checkouts.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))(
    prune_branches_cmd.prune_branches_cmd,
)

pull_requests = add_group(
    app,
    "pull-requests",
    "Open, watch and merge pull requests, dependency updates included.",
)
pull_requests.command(
    "ship",
    epilog=rules_epilog(rules.MERGE_WHEN_GREEN, rules.REBASE_BEFORE_REVIEW),
)(ship_cmd.ship_cmd)
pull_requests.command("watch-ci", epilog=rules_epilog(rules.WATCH_THE_CHECKS))(
    watch_ci_cmd.watch_ci_cmd,
)
pull_requests.command(
    "merge-when-green",
    epilog=rules_epilog(rules.MERGE_WHEN_GREEN, rules.MERGE_COMMIT),
)(merge_when_green_cmd.merge_when_green)
pull_requests.command(
    "renovate",
    epilog=rules_epilog(rules.DEPENDENCY_AUTOMATION, rules.WORK_ACROSS_PROJECTS),
)(renovate_cmd.renovate_cmd)
pull_requests.command(
    "renovate-dry-run",
    epilog=rules_epilog(rules.VALIDATE_RENOVATE),
)(renovate_dry_run_cmd.renovate_dry_run_cmd)

checks = add_group(app, "checks", "Run the project's lints, formatters and tests.")
checks.command(
    "preflight",
    epilog=rules_epilog(
        rules.RUN_THE_CHECKS,
        rules.PREFLIGHT_BEFORE_REVIEW,
        rules.CHECK_EACH_COMMIT,
        rules.TEST_RUNTIMES,
    ),
)(family_cmds.preflight)
checks.command("lint", epilog=rules_epilog(rules.RUN_THE_CHECKS))(family_cmds.lint)
checks.command("fmt", epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.GATE_FORMATTING))(
    family_cmds.fmt,
)
checks.command("gen", epilog=rules_epilog(rules.RUN_THE_CHECKS))(family_cmds.gen)
checks.command(
    "lock",
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.REGENERATE_LOCKS),
)(family_cmds.lock)
checks.command("test", epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.TEST_RUNTIMES))(
    family_cmds.run_tests,
)
checks.command("list", epilog=rules_epilog(rules.RUN_THE_CHECKS))(checks_cmd.checks_cmd)
checks.command("mise-tasks", epilog=rules_epilog(rules.MISE_TASKS))(
    mise_tasks_cmd.mise_tasks,
)

project = add_group(app, "project", "Run the project's tasks, and clean up after it.")
project.command(
    "run",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS),
)(run_cmd.build)
project.command("clean", epilog=rules_epilog(rules.CLEAN))(clean_cli.clean)
# What the lock checks run, so hidden: `checks lock` and `checks lint lock` are for
# people.
for name, command in {
    "lock-mise": lock_cmd.lock_mise_cmd,
    "lock-uv": lock_cmd.lock_uv_cmd,
    "lock-build": lock_cmd.lock_build_cmd,
    "lock-pnpm": lock_cmd.lock_pnpm_cmd,
}.items():
    project.command(name, hidden=True, context_settings=project_wiring.EXTRA_ARGS)(
        command,
    )
project.command("lock-build-check", hidden=True)(lock_cmd.lock_build_check_cmd)
project.command("lock-mise-check", hidden=True)(lock_mise_check_cmd.lock_mise_check_cmd)

setup = add_group(app, "setup", "Check the project's setup against the guidelines.")
setup.command("lint", epilog=rules_epilog(rules.LINT_SETUP))(
    lint_setup_cmd.lint_setup_cmd,
)

commits = add_group(app, "commits", "Check the branch's commits.")
commits.command("lint", epilog=rules_epilog(rules.LINT_COMMITS))(
    lint_commits_cmd.lint_commits_cmd,
)

pins = add_group(app, "pins", "Check and move the project's pins on iglootools/common.")
pins.command("lint", epilog=rules_epilog(rules.COMMON_PINS))(
    lint_common_pins_cmd.lint_common_pins_cmd,
)
pins.command("adopt", epilog=rules_epilog(rules.ADOPT_COMMON))(
    adopt_common_cmd.adopt_common_cmd,
)
# The name another release's sync calls: see checkouts/fromrelease.py.
app.command("adopt-common", hidden=True)(adopt_common_cmd.adopt_common_cmd)

github_settings = add_group(
    app,
    "github-settings",
    "Apply the GitHub settings iglootools repositories share.",
)
github_settings.command("apply", epilog=rules_epilog(rules.GITHUB_SETTINGS))(
    github_settings_cmd.github_settings_cmd,
)

app.add_typer(docs_cli.app, name="docs")
app.add_typer(python.app, name="python")
app.add_typer(demo_cli.app, name="demo")
app.add_typer(workflows_cli.app, name="github-workflows")
# What `checks lint shell` runs.
app.add_typer(shell_cli.app, name="shell", hidden=True)
