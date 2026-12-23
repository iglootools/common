"""The commands repo takes from other groups: running a task, and the checks."""

from iglootools.build import cli as build_cli
from iglootools.checks import cli as checks_cli
from iglootools.repo.cli.app import app

app.command("run", context_settings=build_cli.EXTRA_ARGS)(build_cli.build)


app.command("preflight")(checks_cli.preflight)
app.command("lint")(checks_cli.lint)
app.command("fmt")(checks_cli.fmt)
app.command("gen")(checks_cli.gen)
app.command("lock")(checks_cli.lock)
app.command("test")(checks_cli.run_tests)
app.command("mise-tasks")(checks_cli.mise_tasks)
app.command("checks")(checks_cli.checks_cmd)
