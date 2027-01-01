"""The `iglootools workspace` commands: work on every project of the organization."""

import typer

from iglootools.checkouts.cli.workspace import (
    clone_cmd,
    init_cmd,
    prune_branches_cmd,
    status_cmd,
    sync_cmd,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.grouping import add_group
from iglootools.foundation import rules
from iglootools.pins.cli.workspace import adopt_cmd, lint_cmd as pins_lint_cmd
from iglootools.project import cliwiring as project_wiring
from iglootools.project.cli.workspace import clean_cmd, run_cmd
from iglootools.project.demo.cli.workspace import publish_cmd
from iglootools.pullrequests.cli.workspace import renovate_cmd, renovate_dry_run_cmd
from iglootools.standards.checks.cli.workspace import family_cmds, list_cmd
from iglootools.standards.githubsettings.cli.workspace import apply_cmd
from iglootools.standards.setup.cli.workspace import lint_cmd as setup_lint_cmd

app = typer.Typer(
    help="Work on every repository of the organization, checked out in the workspace.",
    no_args_is_help=True,
)

checkouts = add_group(
    app,
    "checkouts",
    "Set the workspace up, and keep its checkouts in line with GitHub.",
)
checkouts.command("init", epilog=rules_epilog(rules.THE_WORKSPACE))(init_cmd.init_cmd)
checkouts.command(
    "clone",
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS, rules.THE_WORKSPACE),
)(clone_cmd.clone_cmd)
checkouts.command(
    "sync",
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS, rules.THE_WORKSPACE),
)(sync_cmd.sync_cmd)
checkouts.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))(
    status_cmd.status_cmd,
)
checkouts.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))(
    prune_branches_cmd.prune_branches_cmd,
)

pull_requests = add_group(
    app,
    "pull-requests",
    "Preview and merge the dependency updates of every repository.",
)
pull_requests.command(
    "renovate",
    epilog=rules_epilog(rules.DEPENDENCY_AUTOMATION, rules.WORK_ACROSS_PROJECTS),
)(renovate_cmd.renovate_cmd)
pull_requests.command(
    "renovate-dry-run",
    epilog=rules_epilog(rules.VALIDATE_RENOVATE, rules.WORK_ACROSS_PROJECTS),
)(renovate_dry_run_cmd.renovate_dry_run_cmd)

checks = add_group(app, "checks", "Run every project's lints, formatters and tests.")
checks.command(
    "preflight",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(
        rules.RUN_THE_CHECKS,
        rules.PREFLIGHT_BEFORE_REVIEW,
        rules.CHECK_EACH_COMMIT,
    ),
)(family_cmds.preflight_cmd)
for each_family in family_cmds.FAMILIES:
    checks.command(
        each_family,
        context_settings=project_wiring.EXTRA_ARGS,
        epilog=rules_epilog(rules.RUN_THE_CHECKS),
        help=family_cmds.format_family_help(each_family),
    )(family_cmds.build_family_command(each_family))
checks.command("list", epilog=rules_epilog(rules.RUN_THE_CHECKS))(list_cmd.list_cmd)

project = add_group(app, "project", "Run a task in every project, or clean them.")
project.command(
    "run",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS),
)(run_cmd.run_cmd)
project.command("clean", epilog=rules_epilog(rules.CLEAN))(clean_cmd.clean_cmd)

setup = add_group(app, "setup", "Check every project's setup against the guidelines.")
setup.command("lint", epilog=rules_epilog(rules.LINT_SETUP))(
    setup_lint_cmd.lint_cmd,
)

pins = add_group(app, "pins", "Check and move every project's pins on common.")
pins.command("lint", epilog=rules_epilog(rules.COMMON_PINS))(
    pins_lint_cmd.lint_cmd,
)
pins.command("adopt", epilog=rules_epilog(rules.ADOPT_COMMON))(
    adopt_cmd.adopt_cmd,
)

github_settings = add_group(
    app,
    "github-settings",
    "Apply the GitHub settings iglootools repositories share.",
)
github_settings.command("apply", epilog=rules_epilog(rules.GITHUB_SETTINGS))(
    apply_cmd.apply_cmd,
)

demo = add_group(app, "demo", "Publish every project's terminal demo.")
demo.command(
    "publish",
    epilog=rules_epilog(rules.PUBLISH_DEMO, rules.WORK_ACROSS_PROJECTS),
)(publish_cmd.publish_cmd)
