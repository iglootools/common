import json
from pathlib import Path

import pytest

from iglootools.checkout.cli import statustable, syncreport
from iglootools.checkout.cli.syncreport import WORKSPACE_PROJECT
from iglootools.checkout.clone import CloneAction, CloneResult
from iglootools.checkout.status import RepositoryStatus
from iglootools.checkout.sync import (
    SyncPlan,
    SyncProblem,
    SyncProblemKind,
    SyncResult,
    SyncStep,
    SyncStepKind,
    SyncWarning,
    SyncWarningKind,
)
from iglootools.claude.plugins import (
    PluginAction,
    PluginStep,
    PluginStepProblem,
    PluginStepProblemKind,
    PluginSync,
)
from iglootools.cliwiring import OutputFormat
from iglootools.github.client import GitHubError, GitHubErrorKind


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

        statustable.print_status(rows, table)

        text = table.read_text(encoding="utf-8")
        for line in ("✓ clean", "⚠ dirty", "⚠ detached", "\N{EN DASH} absent"):
            assert line in text
        assert "✗ broken" in text
        assert capsys.readouterr().err == "✗ broken: GitHub said no\n"


class TestShowStatus:
    def test_one_repository_prints_as_a_json_object_with_its_problem_worded(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        problem = GitHubError(GitHubErrorKind.REQUEST_FAILED, "GitHub said no")
        row = RepositoryStatus("broken", cloned=True, problem=problem)

        statustable.show_status(row, OutputFormat.JSON, None)

        shown = json.loads(capsys.readouterr().out)
        assert (shown["name"], shown["problem"]) == ("broken", "GitHub said no")

    def test_several_repositories_print_as_a_json_list(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        rows = [RepositoryStatus("a", cloned=True), RepositoryStatus("b", cloned=False)]

        statustable.show_status(rows, OutputFormat.JSON, None)

        shown = json.loads(capsys.readouterr().out)
        assert [row["name"] for row in shown] == ["a", "b"]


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

        ok = syncreport.print_sync(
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

        ok = syncreport.print_sync(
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
        syncreport.print_sync(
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

    def test_the_summary_counts_the_setup_the_caller_printed(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        ok = syncreport.print_sync(
            [],
            [SyncResult("quiet")],
            PluginSync([], []),
            verbose=False,
            dry_run=False,
            setup_problems=1,
            setup_done=True,
        )

        assert not ok
        assert capsys.readouterr().out.splitlines()[-1] == (
            "1 synced, 0 with branches kept, 0 warning(s), 1 problem(s). "
            "Pass --verbose to list what was done."
        )

    def test_a_dry_run_labels_each_line_before_its_mark(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        syncreport.print_sync(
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

        ok = syncreport.print_sync(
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
