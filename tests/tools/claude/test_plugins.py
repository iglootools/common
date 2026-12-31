import json
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from iglootools.tools.claude.listing import user_scoped
from iglootools.tools.claude.plugin import (
    PROJECT_PLUGINS,
    PluginError,
    PluginFailureKind,
)
from iglootools.tools.claude.pluginsync import model, plan, syncing
from iglootools.tools.claude.pluginsync.model import (
    PluginAction,
    PluginStep,
    PluginStepProblem,
    PluginStepProblemKind,
    PluginSyncProblem,
    PluginSyncProblemKind,
)

IGLOOTOOLS = "iglootools@iglootools-plugins"
TY_LSP = "ty-lsp@iglootools-plugins"
OFFICIAL = "gopls-lsp@claude-plugins-official"


class FakeClaude:
    """Plays `claude plugin`: keeps a list of installs, and records each command."""

    def __init__(
        self,
        installs: dict[tuple[str, Path], str],
        *,
        fail: str = "",
        known: tuple[str, ...] = ("claude-plugins-official", "iglootools-plugins"),
        disabled: frozenset[str] = frozenset(),
    ) -> None:
        self.installs = installs
        self.disabled = disabled
        self.fail = fail
        self.known = list(known)
        self.commands: list[tuple[list[str], Path]] = []

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append((list(command), directory))
        match list(command):
            case ["claude", "plugin", "list", "--json"]:
                # Claude Code says whether a plugin is on for the directory asked in.
                entries = [
                    {
                        "id": plugin,
                        "version": version,
                        "scope": "project",
                        "projectPath": str(path),
                        "enabled": path == directory.resolve()
                        and plugin not in self.disabled,
                    }
                    for (plugin, path), version in self.installs.items()
                ]
                return subprocess.CompletedProcess(command, 0, json.dumps(entries), "")
            case ["claude", "plugin", "marketplace", "list", "--json"]:
                listed = json.dumps([{"name": name} for name in self.known])
                return subprocess.CompletedProcess(command, 0, listed, "")
            case ["claude", "plugin", "marketplace", "add", "iglootools/common"]:
                self.known.append("iglootools-plugins")
                return subprocess.CompletedProcess(command, 0, "", "")
            case ["claude", "plugin", "install" | "update", plugin, *_]:
                if plugin == self.fail:
                    return subprocess.CompletedProcess(command, 1, "", "network down")
                self.installs[(plugin, directory.resolve())] = "2.6.0"
                return subprocess.CompletedProcess(command, 0, "", "")
            case _:
                return subprocess.CompletedProcess(command, 0, "", "")


def _project(
    workspace: Path,
    name: str,
    enabled: list[str],
    *,
    declares: bool = True,
) -> tuple[str, Path]:
    path = workspace / name
    (path / ".claude").mkdir(parents=True)
    marketplaces = {
        "iglootools-plugins": {
            "source": {"source": "github", "repo": "iglootools/common"},
        },
    }
    settings = {
        "enabledPlugins": dict.fromkeys(enabled, True),
        **({"extraKnownMarketplaces": marketplaces} if declares else {}),
    }
    (path / ".claude/settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return name, path


def test_an_installed_plugin_is_updated_and_a_missing_one_installed(
    tmp_path: Path,
) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS, TY_LSP])
    claude = FakeClaude({(IGLOOTOOLS, nbkp[1].resolve()): "2.5.0"})
    result = syncing.sync_plugins([nbkp], tmp_path, dry_run=False, run=claude)
    assert result.steps == [
        PluginStep("nbkp", IGLOOTOOLS, PluginAction.UPDATE, "2.6.0"),
        PluginStep("nbkp", TY_LSP, PluginAction.INSTALL, "2.6.0"),
    ]
    assert result.problems == []
    assert (
        ["claude", "plugin", "install", TY_LSP, "--scope", "project"],
        nbkp[1],
    ) in claude.commands


def test_each_marketplace_is_refreshed_once(tmp_path: Path) -> None:
    projects = [
        _project(tmp_path, "nbkp", [IGLOOTOOLS, OFFICIAL]),
        _project(tmp_path, "photree", [IGLOOTOOLS]),
    ]
    claude = FakeClaude({})
    syncing.sync_plugins(projects, tmp_path, dry_run=False, run=claude)
    refreshed = [c for c, _ in claude.commands if c[2:4] == ["marketplace", "update"]]
    assert refreshed == [
        ["claude", "plugin", "marketplace", "update", "claude-plugins-official"],
        ["claude", "plugin", "marketplace", "update", "iglootools-plugins"],
    ]


def test_a_dry_run_only_reads(tmp_path: Path) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS])
    claude = FakeClaude({})
    result = syncing.sync_plugins([nbkp], tmp_path, dry_run=True, run=claude)
    assert result.steps == [PluginStep("nbkp", IGLOOTOOLS, PluginAction.INSTALL)]
    assert [c for c, _ in claude.commands] == [
        ["claude", "plugin", "marketplace", "list", "--json"],
        ["claude", "plugin", "list", "--json"],
    ]


def test_a_failed_install_is_that_plugin_s_problem_alone(tmp_path: Path) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS, TY_LSP])
    claude = FakeClaude({}, fail=TY_LSP)
    result = syncing.sync_plugins([nbkp], tmp_path, dry_run=False, run=claude)
    assert result.steps == [
        PluginStep("nbkp", IGLOOTOOLS, PluginAction.INSTALL, "2.6.0"),
        PluginStep(
            "nbkp",
            TY_LSP,
            PluginAction.INSTALL,
            problem=PluginStepProblem(
                PluginStepProblemKind.COMMAND_FAILED,
                "network down",
            ),
        ),
    ]


def test_unreadable_settings_are_a_problem_and_the_rest_go_on(tmp_path: Path) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS])
    broken = tmp_path / "photree"
    (broken / ".claude").mkdir(parents=True)
    (broken / ".claude/settings.json").write_text("[]", encoding="utf-8")
    result = syncing.sync_plugins(
        [nbkp, ("photree", broken)],
        tmp_path,
        dry_run=False,
        run=FakeClaude({}),
    )
    assert [step.project for step in result.steps] == ["nbkp"]
    [problem] = result.problems
    assert isinstance(problem, PluginSyncProblem)
    assert (problem.kind, problem.name) == (
        PluginSyncProblemKind.UNREADABLE_SETTINGS,
        "photree",
    )
    assert isinstance(problem.error, PluginError)
    assert problem.error.kind == PluginFailureKind.INVALID_SETTINGS


def test_a_marketplace_the_machine_lacks_is_added_from_its_declaration(
    tmp_path: Path,
) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS])
    claude = FakeClaude({}, known=())
    result = syncing.sync_plugins([nbkp], tmp_path, dry_run=False, run=claude)
    assert result.added == ["iglootools-plugins"]
    assert result.problems == []
    assert result.steps == [
        PluginStep("nbkp", IGLOOTOOLS, PluginAction.INSTALL, "2.6.0"),
    ]
    marketplace = [c for c, _ in claude.commands if c[2] == "marketplace"]
    assert [
        "claude",
        "plugin",
        "marketplace",
        "add",
        "iglootools/common",
    ] in marketplace
    assert not [c for c in marketplace if c[3] == "update"]


def test_an_unknown_undeclared_marketplace_is_a_problem(tmp_path: Path) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS], declares=False)
    result = syncing.sync_plugins(
        [nbkp],
        tmp_path,
        dry_run=False,
        run=FakeClaude({}, known=()),
    )
    assert result.added == []
    assert result.problems == [
        PluginSyncProblem(
            PluginSyncProblemKind.UNDECLARED_MARKETPLACE,
            "iglootools-plugins",
        ),
    ]


def test_a_plugin_installed_but_turned_off_in_its_project_is_a_problem(
    tmp_path: Path,
) -> None:
    nbkp = _project(tmp_path, "nbkp", [IGLOOTOOLS, TY_LSP])
    claude = FakeClaude({}, disabled=frozenset({TY_LSP}))
    result = syncing.sync_plugins([nbkp], tmp_path, dry_run=False, run=claude)
    assert result.steps == [
        PluginStep("nbkp", IGLOOTOOLS, PluginAction.INSTALL, "2.6.0"),
        PluginStep(
            "nbkp",
            TY_LSP,
            PluginAction.INSTALL,
            "2.6.0",
            problem=PluginStepProblem(PluginStepProblemKind.NOT_ENABLED),
        ),
    ]
    listings = [d for c, d in claude.commands if c[2:4] == ["list", "--json"]]
    assert nbkp[1] in listings


def test_a_project_plugin_installed_at_user_scope_is_found() -> None:
    listing: list[dict[str, Any]] = [
        {"id": TY_LSP, "scope": "user"},
        {"id": TY_LSP, "scope": "project", "projectPath": "/p"},
        {"id": "other@m", "scope": "user"},
    ]
    assert user_scoped(listing, PROJECT_PLUGINS) == [TY_LSP]
    assert user_scoped(listing[1:], PROJECT_PLUGINS) == []


def test_the_plan_adds_what_is_declared_and_updates_what_is_installed() -> None:
    planned = plan.plan_plugins(
        model.PluginFacts(
            projects=["nbkp"],
            enabled={"nbkp": [IGLOOTOOLS, OFFICIAL, "x@elsewhere"]},
            installed={"nbkp": {OFFICIAL}},
            unreadable=[],
            known={"claude-plugins-official"},
            declared={"iglootools-plugins": "iglootools/common"},
            user_scoped=[],
        ),
    )
    assert planned.to_add == {"iglootools-plugins": "iglootools/common"}
    assert planned.to_refresh == ["claude-plugins-official"]
    assert [(step.plugin, step.action) for step in planned.steps] == [
        (IGLOOTOOLS, PluginAction.INSTALL),
        (OFFICIAL, PluginAction.UPDATE),
        ("x@elsewhere", PluginAction.INSTALL),
    ]
    assert planned.problems == [
        PluginSyncProblem(PluginSyncProblemKind.UNDECLARED_MARKETPLACE, "elsewhere"),
    ]
