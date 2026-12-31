"""The `iglootools workspace` commands: work on every project of the organization."""

import typer

from iglootools.adoption.cli.workspace import adopt_common_cmd
from iglootools.checkouts.cli.workspace import (
    clone_cmd,
    init_cmd,
    prune_branches_cmd,
    status_cmd,
    sync_cmd,
)
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.foundation import rules
from iglootools.pins.cli.workspace import lint_common_pins_cmd
from iglootools.project import cliwiring as project_wiring
from iglootools.project.cli.workspace import run_cmd
from iglootools.pullrequests.cli.workspace import renovate_cmd
from iglootools.standards.cli.workspace import (
    checks_cmd,
    github_settings_cmd,
    lint_setup_cmd,
)

app = typer.Typer(
    help="Work on every repository of the organization, checked out in the workspace.",
    no_args_is_help=True,
)

app.command("init", epilog=rules_epilog(rules.THE_WORKSPACE))(init_cmd.init_cmd)
app.command(
    "clone",
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS, rules.THE_WORKSPACE),
)(clone_cmd.clone_cmd)
app.command(
    "sync",
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS, rules.THE_WORKSPACE),
)(sync_cmd.sync_cmd)
app.command("prune-branches", epilog=rules_epilog(rules.CLEAN_UP_BRANCHES))(
    prune_branches_cmd.prune_branches_cmd,
)
app.command("status", epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS))(
    status_cmd.status_cmd,
)
app.command(
    "run",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS),
)(run_cmd.run_cmd)
app.command(
    "preflight",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.PREFLIGHT_BEFORE_REVIEW),
)(run_cmd.preflight_cmd)
app.command(
    "preflight-quick",
    context_settings=project_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.RUN_THE_CHECKS, rules.CHECK_EACH_COMMIT),
)(run_cmd.preflight_quick_cmd)
for each_family in run_cmd.FAMILIES:
    app.command(
        each_family,
        context_settings=project_wiring.EXTRA_ARGS,
        epilog=rules_epilog(rules.RUN_THE_CHECKS),
        help=run_cmd.format_family_help(each_family),
    )(run_cmd.build_family_command(each_family))
app.command("lint-common-pins", epilog=rules_epilog(rules.COMMON_PINS))(
    lint_common_pins_cmd.lint_common_pins_cmd,
)
app.command("lint-setup", epilog=rules_epilog(rules.LINT_SETUP))(
    lint_setup_cmd.lint_setup_cmd,
)
app.command("checks", epilog=rules_epilog(rules.RUN_THE_CHECKS))(checks_cmd.checks_cmd)
app.command(
    "renovate",
    epilog=rules_epilog(rules.DEPENDENCY_AUTOMATION, rules.WORK_ACROSS_PROJECTS),
)(renovate_cmd.renovate_cmd)
app.command("adopt-common", epilog=rules_epilog(rules.ADOPT_COMMON))(
    adopt_common_cmd.adopt_common_cmd,
)
app.command("github-settings", epilog=rules_epilog(rules.GITHUB_SETTINGS))(
    github_settings_cmd.github_settings_cmd,
)
