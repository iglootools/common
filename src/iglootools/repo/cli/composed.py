"""The commands repo takes from other groups: running a task, and the checks."""

from iglootools import rules
from iglootools.build import cli as build_cli, cliwiring as build_wiring
from iglootools.checks.cli import checks_cmd, family_cmds as checks_cli, mise_tasks_cmd
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.repo.cli.app import app

app.command(
    "run",
    context_settings=build_wiring.EXTRA_ARGS,
    epilog=rules_epilog(rules.WORK_ACROSS_PROJECTS),
)(build_cli.build)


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
