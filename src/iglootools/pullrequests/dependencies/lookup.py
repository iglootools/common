"""
The updates Renovate would propose from a checkout, looked up without writing anything.

Renovate's local platform reads the working tree and only looks updates up: it creates
no branch or pull request and writes no file but the report read here
(dependency-automation.md › Validate and preview the config with Renovate itself).
"""

import json
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path
from typing import Any

from iglootools.services.github.client import resolve_token

TOKEN_VARIABLE = "GITHUB_COM_TOKEN"  # noqa: S105 - the variable's name, not a token
"""Where Renovate reads the token its lookups on github.com need."""

type RunRenovate = Callable[
    [Sequence[str], Path, Mapping[str, str]],
    subprocess.CompletedProcess[str],
]
"""Runs a command in a directory and an environment, both output streams in stdout."""


@dataclass(frozen=True)
class ProposedUpdate:
    """
    A dependency Renovate would update, and the versions it would propose.

    *manager* is Renovate's name for what read *package_file* (`mise`, `pep621`). A
    version is a shortened digest where the dependency is pinned by digest alone.
    """

    manager: str
    package_file: str
    dependency: str
    current_version: str
    proposed_versions: tuple[str, ...]


@dataclass(frozen=True)
class LookupResult:
    """The updates Renovate would propose, and what it logged while looking."""

    updates: tuple[ProposedUpdate, ...]
    log: str


class RenovateFailureKind(StrEnum):
    """How a lookup went wrong."""

    COMMAND_FAILED = auto()
    NO_PACKAGE_FILE = auto()


class RenovateError(OSError):
    """Renovate could not look the updates up: the *kind* of failure, and its *log*."""

    def __init__(self, kind: RenovateFailureKind, log: str) -> None:
        """Keep the *kind* of failure and Renovate's *log*."""
        super().__init__(f"{kind}: {log}")
        self.kind = kind
        self.log = log


_DIGEST_SHOWN = 12


def parse_report(text: str) -> tuple[ProposedUpdate, ...] | None:
    """
    Return the updates in Renovate's JSON report, None when it read no package file.

    None is not "no update": it is all Renovate leaves of a configuration it rejects.
    """
    report: dict[str, Any] = json.loads(text)
    files = [
        (manager, package_file)
        for repository in report["repositories"].values()
        for manager, package_files in repository.get("packageFiles", {}).items()
        for package_file in package_files
    ]
    if not files:
        return None
    return tuple(
        ProposedUpdate(
            manager,
            package_file["packageFile"],
            dependency.get("depName") or "",
            _version(dependency.get("currentValue"), dependency.get("currentDigest")),
            tuple(
                sorted(
                    {
                        _version(new.get("newVersion"), new.get("newDigest"))
                        for new in updates
                    },
                ),
            ),
        )
        for manager, package_file in files
        for dependency in package_file["deps"]
        if (updates := dependency.get("updates") or [])
    )


def _version(version: str | None, digest: str | None) -> str:
    return version or (digest or "")[:_DIGEST_SHOWN]


def run_renovate(
    command: Sequence[str],
    directory: Path,
    environ: Mapping[str, str],
) -> subprocess.CompletedProcess[str]:
    """Run *command* in *directory* and *environ*, both output streams in stdout."""
    return subprocess.run(
        command,
        cwd=directory,
        env=dict(environ),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )


def look_up(
    root: Path,
    *,
    renovate: Sequence[str] = ("renovate",),
    environ: Mapping[str, str] = os.environ,
    run: RunRenovate = run_renovate,
) -> LookupResult:
    """
    Return the updates Renovate would propose for the checkout at *root*.

    *renovate* is the command that starts it, the one on PATH by default.
    The token is GITHUB_COM_TOKEN, or else the one `gh` would use; LOG_LEVEL sets how
    much Renovate logs, its warnings by default. Raises RenovateError when Renovate
    fails or reads no package file, and GitHubError when there is no token.
    """
    with tempfile.TemporaryDirectory() as directory:
        report = Path(directory) / "report.json"
        ran = run(
            [
                *renovate,
                "--platform=local",
                "--dry-run=lookup",
                "--report-type=file",
                f"--report-path={report}",
            ],
            root,
            {
                **environ,
                TOKEN_VARIABLE: environ.get(TOKEN_VARIABLE)
                or resolve_token(root, environ=environ),
                "LOG_LEVEL": environ.get("LOG_LEVEL") or "warn",
            },
        )
        if ran.returncode != 0:
            raise RenovateError(RenovateFailureKind.COMMAND_FAILED, ran.stdout)
        updates = parse_report(report.read_text(encoding="utf-8"))
    if updates is None:
        raise RenovateError(RenovateFailureKind.NO_PACKAGE_FILE, ran.stdout)
    return LookupResult(updates, ran.stdout)
