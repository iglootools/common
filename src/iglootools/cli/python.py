"""The `iglootools repo python` commands: build, reinstall, versions."""

import typer

from iglootools.cliwiring.epilog import rules_epilog
from iglootools.foundation import rules
from iglootools.project.python import cli as python_cli
from iglootools.standards.python import cli as lint_cli

app = typer.Typer(
    help="Build and check a Python project managed with uv.",
    no_args_is_help=True,
)

app.command("verify-version", epilog=rules_epilog(rules.GUARD_ZERO_RELEASE))(
    python_cli.verify_version,
)
app.command(epilog=rules_epilog(rules.BUILD_AND_VERIFY, rules.GUARD_ZERO_RELEASE))(
    python_cli.build,
)
app.command(epilog=rules_epilog(rules.INSTALL_TASKS))(python_cli.reinstall)
app.command("dev-version", epilog=rules_epilog(rules.REHEARSE_ON_TEST_PYPI))(
    python_cli.dev_version_cmd,
)
# What `checks lint python` runs.
app.command("lint", hidden=True, epilog=rules_epilog(rules.PYTHON_LINT))(
    lint_cli.lint_code,
)
