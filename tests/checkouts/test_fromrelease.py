from pathlib import Path

from iglootools.checkouts.fromrelease import Scope, adopt_command
from iglootools.foundation.versions import parse_version


def test_the_release_adopted_is_the_one_that_runs() -> None:
    assert adopt_command(
        Scope.WORKSPACE,
        Path("/work"),
        parse_version("6.20.0"),
        dry_run=True,
    ) == [
        *("mise", "exec", "--", "uvx", "--from"),
        "iglootools @ git+https://github.com/iglootools/common@v6.20.0",
        *("iglootools", "--root", "/work", "workspace", "pins", "adopt", "6.20.0"),
        *("--skip-plugin", "--dry-run"),
    ]


def test_a_real_run_is_not_a_dry_run() -> None:
    command = adopt_command(
        Scope.REPO,
        Path("/work"),
        parse_version("6.20.0"),
        dry_run=False,
    )
    assert "repo" in command
    assert "--dry-run" not in command
