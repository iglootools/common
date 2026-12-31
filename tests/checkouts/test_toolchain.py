import base64
import json
import subprocess
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.checkouts import setup, setupfiles, toolchain
from iglootools.checkouts.setup import SetupFailure, SetupResult, SetupStepKind
from iglootools.checkouts.toolchain import Toolchain, ToolchainError, ToolchainErrorKind
from iglootools.foundation.versions import parse_version
from iglootools.services.github.client import GitHub
from iglootools.tools.claude import plugin

ROOT = Path(__file__).resolve().parents[2]
MISE = dedent("""\
    [tools]
    python = "3.15.2"
    uv = "0.13.7"
    shellcheck = "0.11.0"

    [env]
    UV_PYTHON = { value = "{{ tools.python.path }}", tools = true }
    UV_PYTHON_DOWNLOADS = "never"
    UV_PYTHON_PREFERENCE = "only-system"

    [settings]
    lockfile = true
    experimental = true
    python.uv_venv_auto = "source"

    [deps.uv]
    auto = true

    [tasks.lint]
    run = "ruff check ."
    """)
TOOLCHAIN = Toolchain(
    parse_version("2.5.0"),
    ">=3.14,<3.16",
    toolchain.select(tomllib.loads(MISE), toolchain.INHERITED)[0],
)
PYPROJECT = '[project]\nname = "iglootools"\nrequires-python = ">=3.14,<3.16"\n'


def _github(
    files: Mapping[str, str],
    tags: Sequence[str] = ("v2.4.1", "v2.5.0"),
    read_at: str = "v2.5.0",
) -> GitHub:
    def transport(
        _method: str,
        url: str,
        _headers: Mapping[str, str],
        _body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix("https://api.github.com/repos/iglootools/common")
        if path.startswith("/tags?"):
            listed = [{"name": tag} for tag in tags] if path.endswith("page=1") else []
            return 200, json.dumps(listed).encode()
        name, _, ref = path.removeprefix("/contents/").partition("?ref=")
        assert ref == read_at, f"read at {read_at}"
        if name not in files:
            return 404, b'{"message": "Not Found"}'
        content = base64.b64encode(files[name].encode()).decode()
        return 200, json.dumps({"content": content}).encode()

    return GitHub("t", transport=transport)


def test_the_recommended_toolchain_is_common_s_newest_release_and_its_pins() -> None:
    github = _github({"mise.toml": MISE, "pyproject.toml": PYPROJECT})
    assert toolchain.recommended(github) == TOOLCHAIN


def test_a_release_without_a_pin_names_what_it_lacks() -> None:
    lacking = MISE.replace('python.uv_venv_auto = "source"\n', "")
    github = _github({"mise.toml": lacking, "pyproject.toml": PYPROJECT})
    with pytest.raises(ToolchainError) as raised:
        toolchain.recommended(github)
    assert (raised.value.kind, raised.value.tag, raised.value.missing) == (
        ToolchainErrorKind.MISSING_PIN,
        "v2.5.0",
        ("mise.toml [settings] python.uv_venv_auto",),
    )


def test_a_named_release_is_read_at_its_own_tag() -> None:
    github = _github({"mise.toml": MISE, "pyproject.toml": PYPROJECT}, read_at="v2.4.1")
    assert toolchain.at_release(github, parse_version("2.4.1")) == Toolchain(
        parse_version("2.4.1"),
        TOOLCHAIN.requires_python,
        TOOLCHAIN.mise,
    )


def test_no_release_at_all_is_an_error() -> None:
    with pytest.raises(ToolchainError) as raised:
        toolchain.recommended(_github({}, tags=()))
    assert raised.value.kind == ToolchainErrorKind.NO_RELEASE


def test_the_workspace_mise_config_holds_the_inherited_entries_only() -> None:
    written = tomllib.loads(setupfiles.render_mise_config(TOOLCHAIN))
    assert written == {
        "tools": {"python": "3.15.2", "uv": "0.13.7"},
        "env": {
            "UV_PYTHON": {"value": "{{ tools.python.path }}", "tools": True},
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_PYTHON_PREFERENCE": "only-system",
        },
        "settings": {"experimental": True, "python": {"uv_venv_auto": "source"}},
        "deps": {"uv": {"auto": True}},
    }


def test_every_inherited_entry_is_in_common_s_own_mise_config() -> None:
    # Common's mise.toml is the guidelines' working example: an entry renamed or
    # dropped there must be renamed or dropped in INHERITED too, or sync stops
    # setting the workspace up.
    common = tomllib.loads((ROOT / "mise.toml").read_text(encoding="utf-8"))
    entries, missing = toolchain.select(common, toolchain.INHERITED)
    assert [toolchain.describe_key(path) for path in missing] == []
    written = tomllib.loads(
        setupfiles.render_mise_config(
            Toolchain(parse_version("2.5.0"), ">=3.14", entries),
        ),
    )
    assert {
        path: toolchain.lookup(written, path) for path in toolchain.INHERITED
    } == dict(entries)


def test_the_workspace_pyproject_pins_the_release() -> None:
    pyproject = setupfiles.render_pyproject(TOOLCHAIN)
    assert (
        '"iglootools @ git+https://github.com/iglootools/common@v2.5.0",' in pyproject
    )
    assert 'requires-python = ">=3.14,<3.16"' in pyproject
    assert "package = false" in pyproject


def test_a_value_toml_cannot_hold_is_refused() -> None:
    odd = Toolchain(
        parse_version("2.5.0"),
        ">=3.14",
        ((("tools", "python"), object()),),
    )
    with pytest.raises(setupfiles.UnrenderableValueError):
        setupfiles.render_mise_config(odd)


class FakeTools:
    """Play mise and uv: `uv sync` makes the lock and the environment."""

    def __init__(self, *, failing: str = "") -> None:
        self.failing = failing
        self.commands: list[list[str]] = []

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        if self.failing in command:
            return subprocess.CompletedProcess(command, 1, "", "no network")
        if "sync" in command:
            (directory / "uv.lock").write_text("lock", encoding="utf-8")
            (directory / ".venv").mkdir(exist_ok=True)
        return subprocess.CompletedProcess(command, 0, "", "")


def _set_up(
    workspace: Path,
    found: Toolchain,
    tools: FakeTools,
) -> SetupResult:
    steps = setup.plan_set_up(setup.read_setup_state(workspace), found)
    return setup.set_up(workspace, steps, run=tools)


def _kinds(result: SetupResult) -> list[tuple[SetupStepKind, str]]:
    return [(step.kind, step.name or str(step.version)) for step in result.done]


def test_set_up_writes_trusts_and_installs_then_has_nothing_left(
    tmp_path: Path,
) -> None:
    tools = FakeTools()
    first = _set_up(tmp_path, TOOLCHAIN, tools)
    assert _kinds(first) == [
        (SetupStepKind.WRITE, "mise.toml"),
        (SetupStepKind.WRITE, "pyproject.toml"),
        (SetupStepKind.WRITE, ".claude/settings.json"),
        (SetupStepKind.INSTALL, "2.5.0"),
    ]
    assert first.problems == []
    assert tools.commands == [
        ["mise", "trust", "--quiet", str(tmp_path / "mise.toml")],
        ["mise", "exec", "--", "uv", "sync", "--python", "3.15.2"],
    ]
    assert _set_up(tmp_path, TOOLCHAIN, tools) == SetupResult()


def test_a_new_release_rewrites_only_what_changed(tmp_path: Path) -> None:
    _set_up(tmp_path, TOOLCHAIN, FakeTools())
    newer = Toolchain(parse_version("2.6.0"), ">=3.14,<3.16", TOOLCHAIN.mise)
    result = _set_up(tmp_path, newer, FakeTools())
    assert _kinds(result) == [
        (SetupStepKind.WRITE, "pyproject.toml"),
        (SetupStepKind.INSTALL, "2.6.0"),
    ]
    assert "@v2.6.0" in (tmp_path / "pyproject.toml").read_text(encoding="utf-8")


def test_planning_writes_nothing(tmp_path: Path) -> None:
    steps = setup.plan_set_up(setup.read_setup_state(tmp_path), TOOLCHAIN)
    assert [step.kind for step in steps] == [
        SetupStepKind.WRITE,
        SetupStepKind.WRITE,
        SetupStepKind.WRITE,
        SetupStepKind.INSTALL,
    ]
    assert list(tmp_path.iterdir()) == []


def test_a_failed_install_is_a_problem(tmp_path: Path) -> None:
    result = _set_up(tmp_path, TOOLCHAIN, FakeTools(failing="sync"))
    assert _kinds(result) == [
        (SetupStepKind.WRITE, "mise.toml"),
        (SetupStepKind.WRITE, "pyproject.toml"),
        (SetupStepKind.WRITE, ".claude/settings.json"),
    ]
    assert result.problems == [
        SetupFailure(
            ("mise", "exec", "--", "uv", "sync", "--python", "3.15.2"),
            "no network",
        ),
    ]


def test_a_create_step_makes_the_directory(tmp_path: Path) -> None:
    step = setup.SetupStep(SetupStepKind.CREATE, name=".iglootools-workspace")
    result = setup.set_up(tmp_path, [step], run=FakeTools())
    assert result.done == [step]
    assert (tmp_path / ".iglootools-workspace").is_dir()


def test_set_up_enables_the_plugin_as_projects_declare_it(tmp_path: Path) -> None:
    _set_up(tmp_path, TOOLCHAIN, FakeTools())
    assert plugin.enabled_plugins(tmp_path) == sorted(
        [plugin.PLUGIN, *plugin.PROJECT_PLUGINS],
    )
    assert plugin.declared_marketplaces(tmp_path) == {
        plugin.MARKETPLACE: "iglootools/common",
    }


def test_rewriting_only_the_claude_settings_installs_nothing(tmp_path: Path) -> None:
    _set_up(tmp_path, TOOLCHAIN, FakeTools())
    (tmp_path / setup.CLAUDE_SETTINGS).write_text("{}\n", encoding="utf-8")
    tools = FakeTools()
    assert _kinds(_set_up(tmp_path, TOOLCHAIN, tools)) == [
        (SetupStepKind.WRITE, ".claude/settings.json"),
    ]
    assert tools.commands == []
