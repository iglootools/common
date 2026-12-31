import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from iglootools.pullrequests.dependencies.everywhere import (
    LookupSkipReason,
    ProjectLookup,
    look_up_in,
)
from iglootools.pullrequests.dependencies.lookup import (
    LookupResult,
    ProposedUpdate,
    RenovateError,
    RenovateFailureKind,
)
from iglootools.services.github.repositories import OrganizationRepository

NBKP = OrganizationRepository(
    "nbkp",
    archived=False,
    default_branch="main",
    ssh_url="",
    https_url="",
)
UV = {"depName": "uv", "currentValue": "0.13", "updates": [{"newVersion": "0.14"}]}
MISE_FILE = {"packageFile": "mise.toml", "deps": [UV]}
REPORT = json.dumps(
    {"repositories": {"local": {"packageFiles": {"mise": [MISE_FILE]}}}},
)


class FakeRenovate:
    """Write a report with one update, and return the given status."""

    def __init__(self, status: int = 0) -> None:
        self.status = status
        self.ran: list[tuple[list[str], Path]] = []
        self.environ: dict[str, str] = {}

    def __call__(
        self,
        command: Sequence[str],
        directory: Path,
        environ: Mapping[str, str],
    ) -> subprocess.CompletedProcess[str]:
        self.ran.append((list(command[:5]), directory))
        self.environ = dict(environ)
        path = command[-1].removeprefix("--report-path=")
        Path(path).write_text(REPORT, encoding="utf-8")
        return subprocess.CompletedProcess(command, self.status, "a warning\n")


def _checkout(workspace: Path, *, config: bool = True) -> Path:
    path = workspace / "nbkp"
    (path / ".git").mkdir(parents=True)
    if config:
        (path / "renovate.json").write_text("{}", encoding="utf-8")
    return path


def _look_up(workspace: Path, fake: FakeRenovate) -> ProjectLookup:
    environ = {
        "GH_TOKEN": "t",
        "VIRTUAL_ENV": "/common/.venv",
        "PATH": "/common/.venv/bin:/usr/bin",
    }
    return look_up_in(workspace, NBKP, environ=environ, run=fake)


class TestLookUpIn:
    def test_the_projects_own_renovate_runs_in_its_checkout(
        self,
        tmp_path: Path,
    ) -> None:
        path = _checkout(tmp_path)
        fake = FakeRenovate()
        update = ProposedUpdate("mise", "mise.toml", "uv", "0.13", ("0.14",))
        assert _look_up(tmp_path, fake) == ProjectLookup(
            "nbkp",
            LookupResult((update,), "a warning\n"),
        )
        assert fake.ran == [(["mise", "exec", "--no-deps", "--", "renovate"], path)]

    def test_the_callers_virtual_environment_does_not_reach_it(
        self,
        tmp_path: Path,
    ) -> None:
        _checkout(tmp_path)
        fake = FakeRenovate()
        _look_up(tmp_path, fake)
        assert "VIRTUAL_ENV" not in fake.environ
        assert fake.environ["PATH"] == "/usr/bin"

    def test_a_failure_is_the_projects_outcome(self, tmp_path: Path) -> None:
        _checkout(tmp_path)
        outcome = _look_up(tmp_path, FakeRenovate(status=1)).outcome
        assert isinstance(outcome, RenovateError)
        assert outcome.kind == RenovateFailureKind.COMMAND_FAILED

    def test_a_repository_not_cloned_is_skipped(self, tmp_path: Path) -> None:
        fake = FakeRenovate()
        found = _look_up(tmp_path, fake)
        assert found == ProjectLookup("nbkp", LookupSkipReason.NOT_CLONED)
        assert fake.ran == []

    def test_a_project_without_renovate_json_is_skipped(self, tmp_path: Path) -> None:
        _checkout(tmp_path, config=False)
        fake = FakeRenovate()
        found = _look_up(tmp_path, fake)
        assert found == ProjectLookup("nbkp", LookupSkipReason.NO_CONFIG)
        assert fake.ran == []
