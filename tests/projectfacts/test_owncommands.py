from collections.abc import Sequence
from pathlib import Path

from iglootools.projectfacts.owncommands import located, run_each
from iglootools.projectfacts.settings import OwnCommand


def test_every_command_runs_and_those_that_failed_are_returned() -> None:
    machines = OwnCommand("clean", "machines", ("iglootools-demo", "clean"), "Delete")
    cache = OwnCommand("clean", "cache", ("pnpm", "prune"), "Prune")
    calls: list[Sequence[str]] = []

    def execute(argv: Sequence[str]) -> int:
        calls.append(argv)
        return 1 if "iglootools-demo" in argv else 0

    assert run_each([machines, cache], execute, options=["--dry-run"]) == [machines]
    assert calls == [
        ["uv", "run", "--no-sync", "iglootools-demo", "clean", "--dry-run"],
        ["pnpm", "prune", "--dry-run"],
    ]


def test_a_program_on_the_path_runs_by_its_name(tmp_path: Path) -> None:
    argv = located(["pnpm", "build"], tmp_path, which=lambda _: "/bin/pnpm")
    assert argv == ["pnpm", "build"]
