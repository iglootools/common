from pathlib import Path

import pytest
from typer.testing import CliRunner

from iglootools.claude.plugins import (
    PluginAction,
    PluginStep,
    PluginStepProblem,
    PluginStepProblemKind,
    PluginSync,
)
from iglootools.cli import app
from iglootools.github.client import GitHubError, GitHubErrorKind
from iglootools.versions import parse_version
from iglootools.workspace.cli import (
    status_cmd as workspace_status,
    sync_cmd as workspace_sync,
)
from iglootools.workspace.cli.sync_cmd import WORKSPACE_PROJECT
from iglootools.workspace.clone import CloneAction, CloneResult
from iglootools.workspace.status import RepositoryStatus
from iglootools.workspace.sync import (
    SyncPlan,
    SyncProblem,
    SyncProblemKind,
    SyncResult,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)
from iglootools.workspace.toolchain import SetupResult, SetupStep, SetupStepKind

runner = CliRunner()


def test_init_refuses_a_git_checkout(git_repo: Path) -> None:
    result = runner.invoke(app, ["--root", str(git_repo), "workspace", "init"])
    assert result.exit_code == 2
    assert "is a git checkout" in result.output
    assert not (git_repo / ".iglootools-workspace").exists()


class TestPrintStatus:
    def test_each_row_is_marked_by_how_its_repository_stands(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        table = tmp_path / "status.txt"
        rows = [
            RepositoryStatus("clean", cloned=True, branch="main"),
            RepositoryStatus("dirty", cloned=True, branch="main", changes=2),
            RepositoryStatus("detached", cloned=True),
            RepositoryStatus("absent", cloned=False),
            RepositoryStatus(
                "broken",
                cloned=True,
                problem=GitHubError(GitHubErrorKind.REQUEST_FAILED, "GitHub said no"),
            ),
        ]

        workspace_status.print_status(rows, table)

        text = table.read_text(encoding="utf-8")
        for line in ("✓ clean", "⚠ dirty", "⚠ detached", "\N{EN DASH} absent"):
            assert line in text
        assert "✗ broken" in text
        assert capsys.readouterr().err == "✗ broken: GitHub said no\n"


DIRTY = SyncWarning(SyncWarningKind.UNCOMMITTED_ON_MERGED, "feat/x")
DIVERGED = SyncProblem(SyncProblemKind.DIVERGED, branch="main")
FAST_FORWARDED = SyncStep(SyncStepKind.FAST_FORWARDED, branch="main")


class TestPrintSync:
    def test_a_block_is_marked_by_the_worst_its_repository_had(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        synced = [
            SyncResult("quiet"),
            SyncResult("warned", SyncPlan("warned", warnings=[DIRTY])),
            SyncResult("broken", problems=[DIVERGED]),
        ]

        ok = workspace_sync.print_sync(
            SetupResult(),
            [],
            synced,
            PluginSync([], []),
            verbose=True,
            dry_run=False,
        )

        out, err = capsys.readouterr()
        assert not ok
        assert out.splitlines() == [
            "✓ quiet: up to date",
            "⚠ warned:",
            "✗ broken:",
            "3 synced, 0 with branches kept, 1 warning(s), 1 problem(s).",
        ]
        assert err.splitlines() == [
            "  ⚠ has uncommitted changes on feat/x, which merged; kept",
            "  ✗ main has commits origin/main lacks; left as it is",
        ]

    def test_by_default_only_warnings_and_problems_follow_a_repository(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        synced = [
            SyncResult("pruned", steps=[FAST_FORWARDED]),
            SyncResult(
                "warned",
                SyncPlan("warned", warnings=[DIRTY]),
                steps=[FAST_FORWARDED],
            ),
            SyncResult("broken", problems=[DIVERGED]),
        ]

        ok = workspace_sync.print_sync(
            SetupResult(
                done=[SetupStep(SetupStepKind.INSTALL, version=parse_version("4.1.0"))],
            ),
            [CloneResult("new", CloneAction.CLONED)],
            synced,
            PluginSync([], []),
            verbose=False,
            dry_run=False,
        )

        out, err = capsys.readouterr()
        assert not ok
        assert out.splitlines() == [
            "✓ pruned",
            "⚠ warned:",
            "✗ broken:",
            (
                "3 synced, 0 with branches kept, 1 warning(s), 1 problem(s). "
                "Pass --verbose to list what was done."
            ),
        ]
        assert err.splitlines() == [
            "  ⚠ has uncommitted changes on feat/x, which merged; kept",
            "  ✗ main has commits origin/main lacks; left as it is",
        ]

    def test_by_default_nothing_done_needs_no_verbose_hint(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        workspace_sync.print_sync(
            SetupResult(),
            [],
            [SyncResult("quiet")],
            PluginSync([], []),
            verbose=False,
            dry_run=False,
        )

        assert capsys.readouterr().out.splitlines() == [
            "✓ quiet",
            "1 synced, 0 with branches kept, 0 warning(s), 0 problem(s).",
        ]

    def test_a_dry_run_labels_each_line_before_its_mark(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        workspace_sync.print_sync(
            SetupResult(),
            [CloneResult("new", CloneAction.CLONED)],
            [],
            PluginSync([], []),
            verbose=True,
            dry_run=True,
        )

        assert capsys.readouterr().out.splitlines() == [
            "[dry-run] ✓ Would clone new",
            "[dry-run] 0 synced, 0 with branches kept, 0 warning(s), 0 problem(s).",
        ]

    def test_the_workspace_plugins_print_outside_every_repository(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        steps = [
            PluginStep(
                WORKSPACE_PROJECT,
                "iglootools@m",
                PluginAction.INSTALL,
                "4.8.0",
            ),
            PluginStep(
                WORKSPACE_PROJECT,
                "lsp@m",
                PluginAction.INSTALL,
                problem=PluginStepProblem(PluginStepProblemKind.COMMAND_FAILED, "no"),
            ),
        ]

        ok = workspace_sync.print_sync(
            SetupResult(),
            [],
            [SyncResult("quiet")],
            PluginSync(steps, []),
            verbose=True,
            dry_run=False,
        )

        out, err = capsys.readouterr()
        assert not ok
        assert out.splitlines()[:2] == [
            "✓ workspace: install plugin iglootools@m: 4.8.0",
            "✓ quiet: up to date",
        ]
        assert err.splitlines() == [
            "✗ workspace: lsp@m: claude plugin install failed: no",
        ]
