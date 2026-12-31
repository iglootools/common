import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from iglootools.preflight import requirements
from iglootools.preflight.requirements import (
    CLAUDE,
    DEPENDENCIES,
    GIT,
    GITHUB_TOKEN,
    MISE,
    MISE_TOOLS,
    Result,
    Status,
)


def _which(*present: str) -> requirements.Which:
    return lambda name: f"/usr/bin/{name}" if name in present else None


def _gh(stdout: str, returncode: int = 0) -> requirements.Run:
    def run(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        assert list(command) == ["gh", "auth", "token"]
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    return run


def test_programs_are_found_on_path(tmp_path: Path) -> None:
    results = requirements.check(
        (GIT, CLAUDE),
        tmp_path,
        environ={},
        which=_which("git"),
    )
    assert results == [
        Result(GIT, Status.FOUND, path="/usr/bin/git"),
        Result(CLAUDE, Status.NOT_ON_PATH),
    ]


@pytest.mark.parametrize(
    ("environ", "which", "run", "expected"),
    [
        (
            {"GH_TOKEN": "t"},
            _which(),
            _gh(""),
            Result(GITHUB_TOKEN, Status.TOKEN_FROM_VARIABLE, variable="GH_TOKEN"),
        ),
        (
            {"GITHUB_TOKEN": "t"},
            _which(),
            _gh(""),
            Result(
                GITHUB_TOKEN,
                Status.TOKEN_FROM_VARIABLE,
                variable="GITHUB_TOKEN",
            ),
        ),
        (
            {},
            _which("gh"),
            _gh("gho_x\n"),
            Result(GITHUB_TOKEN, Status.TOKEN_FROM_GH),
        ),
        (
            {},
            _which("gh"),
            _gh("", returncode=1),
            Result(GITHUB_TOKEN, Status.GH_NOT_LOGGED_IN),
        ),
        (
            {},
            _which(),
            _gh(""),
            Result(GITHUB_TOKEN, Status.NO_TOKEN_NOR_GH),
        ),
    ],
)
def test_the_github_token_comes_from_the_environment_or_gh(
    tmp_path: Path,
    environ: dict[str, str],
    which: requirements.Which,
    run: requirements.Run,
    expected: Result,
) -> None:
    assert requirements.check(
        (GITHUB_TOKEN,),
        tmp_path,
        environ=environ,
        which=which,
        run=run,
    ) == [expected]


def test_each_requirement_names_the_subsystems_that_need_it() -> None:
    assert requirements.needed_by(GIT) == [
        "repo",
        "repo github-workflows link-report",
        "repo github-workflows retry-scheduled",
        "common",
        "repo pins adopt",
        "workspace",
        "workspace checkouts sync",
        "workspace project run",
        "workspace pins adopt",
        "doctor --tasks",
    ]
    assert requirements.needed_by(MISE) == [
        "common",
        "repo pins adopt",
        "workspace checkouts sync",
        "workspace project run",
        "workspace pins adopt",
        "repo project run",
        "doctor --tasks",
    ]
    assert requirements.needed_by(CLAUDE) == [
        "common",
        "repo pins adopt",
        "workspace pins adopt",
    ]


def test_preflight_checks_every_requirement_once() -> None:
    assert requirements.ALL == (
        GIT,
        GITHUB_TOKEN,
        MISE,
        CLAUDE,
        MISE_TOOLS,
        DEPENDENCIES,
    )


def _mise(stdout: str, returncode: int = 0) -> requirements.Run:
    def run(
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        assert list(command[:1]) == ["mise"]
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    return run


def test_a_missing_mise_tool_is_named(tmp_path: Path) -> None:
    listed = (
        '{"dprint": [{"version": "0.65.0", "installed": true}],'
        ' "rumdl": [{"version": "0.2.0", "installed": false}]}'
    )
    assert requirements.check(
        (MISE_TOOLS,),
        tmp_path,
        environ={},
        which=_which("mise"),
        run=_mise(listed),
    ) == [Result(MISE_TOOLS, Status.TOOLS_MISSING, items=("rumdl@0.2.0",))]


def test_stale_dependencies_say_what_changed(tmp_path: Path) -> None:
    dry_run = "mise [dry-run] Would install: uv (uv.lock changed)\n"
    assert requirements.check(
        (DEPENDENCIES,),
        tmp_path,
        environ={},
        which=_which("mise"),
        run=_mise(dry_run),
    ) == [
        Result(
            DEPENDENCIES,
            Status.DEPENDENCIES_STALE,
            items=("uv (uv.lock changed)",),
        ),
    ]


def test_installed_dependencies_are_up_to_date(tmp_path: Path) -> None:
    assert requirements.check(
        (DEPENDENCIES,),
        tmp_path,
        environ={},
        which=_which("mise"),
        run=_mise(""),
    ) == [Result(DEPENDENCIES, Status.DEPENDENCIES_UP_TO_DATE)]


def test_a_met_status_is_ok_and_a_missing_one_is_not() -> None:
    assert Result(GIT, Status.FOUND, path="/usr/bin/git").ok
    assert not Result(GIT, Status.NOT_ON_PATH).ok
