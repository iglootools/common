import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from iglootools.pullrequests.dependencies.lookup import (
    ProposedUpdate,
    RenovateError,
    RenovateFailureKind,
    RunRenovate,
    look_up,
    parse_report,
)

DIGEST = "0123456789abcdef0123456789abcdef01234567"


def _report(*dependencies: dict[str, object]) -> str:
    files = {"mise": [{"packageFile": "mise.toml", "deps": list(dependencies)}]}
    return json.dumps({"repositories": {"local": {"packageFiles": files}}})


EMPTY = json.dumps({"repositories": {"local": {"packageFiles": {}}}})
UV = ProposedUpdate("mise", "mise.toml", "uv", "0.13", ("0.14", "1.0"))
UV_REPORT = _report(
    {
        "depName": "uv",
        "currentValue": "0.13",
        "updates": [
            {"newVersion": "1.0"},
            {"newVersion": "0.14"},
            {"newVersion": "1.0"},
        ],
    },
)


class TestParseReport:
    def test_each_proposed_version_is_listed_once(self) -> None:
        assert parse_report(UV_REPORT) == (UV,)

    def test_a_dependency_without_updates_is_left_out(self) -> None:
        report = _report({"depName": "a", "updates": []}, {"depName": "b"})
        assert parse_report(report) == ()

    def test_a_digest_stands_for_a_missing_version(self) -> None:
        report = _report(
            {
                "depName": "action",
                "currentValue": None,
                "currentDigest": DIGEST,
                "updates": [{"newDigest": DIGEST[::-1]}],
            },
        )
        assert parse_report(report) == (
            ProposedUpdate(
                "mise",
                "mise.toml",
                "action",
                DIGEST[:12],
                (DIGEST[::-1][:12],),
            ),
        )

    def test_no_package_file_is_not_no_update(self) -> None:
        assert parse_report(EMPTY) is None


def _fake_renovate(
    report: str,
    seen: dict[str, str],
    status: int = 0,
) -> RunRenovate:
    def run(
        command: Sequence[str],
        _directory: Path,
        environ: Mapping[str, str],
    ) -> subprocess.CompletedProcess[str]:
        seen.update(environ)
        path = command[-1].removeprefix("--report-path=")
        Path(path).write_text(report, encoding="utf-8")
        return subprocess.CompletedProcess(command, status, "a warning\n")

    return run


class TestLookUp:
    def test_the_updates_come_with_what_renovate_logged(self, tmp_path: Path) -> None:
        seen: dict[str, str] = {}
        found = look_up(
            tmp_path,
            environ={"GH_TOKEN": "from-gh"},
            run=_fake_renovate(UV_REPORT, seen),
        )
        assert found.updates == (UV,)
        assert found.log == "a warning\n"
        assert seen["GITHUB_COM_TOKEN"] == "from-gh"
        assert seen["LOG_LEVEL"] == "warn"

    def test_renovates_own_variables_win(self, tmp_path: Path) -> None:
        environ = {"GITHUB_COM_TOKEN": "own", "GH_TOKEN": "gh", "LOG_LEVEL": "debug"}
        seen: dict[str, str] = {}
        look_up(tmp_path, environ=environ, run=_fake_renovate(UV_REPORT, seen))
        assert seen == environ

    @pytest.mark.parametrize(
        ("report", "status", "kind"),
        [
            (EMPTY, 0, RenovateFailureKind.NO_PACKAGE_FILE),
            (UV_REPORT, 1, RenovateFailureKind.COMMAND_FAILED),
        ],
    )
    def test_a_lookup_that_did_not_happen_raises(
        self,
        tmp_path: Path,
        report: str,
        status: int,
        kind: RenovateFailureKind,
    ) -> None:
        with pytest.raises(RenovateError) as raised:
            look_up(
                tmp_path,
                environ={"GH_TOKEN": "t"},
                run=_fake_renovate(report, {}, status),
            )
        assert raised.value.kind == kind
        assert raised.value.log == "a warning\n"
