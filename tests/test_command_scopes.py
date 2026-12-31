"""
`iglootools repo` and `iglootools workspace` offer the same commands.

docs/internals.md › Give repo and workspace the same commands.
"""

from collections.abc import Iterator

import typer
from typer.core import TyperGroup

from iglootools.cli import repo as repo_scope, workspace as workspace_scope
from iglootools.common import cli as common_scope

_ONE_BRANCH = "works on the branch checked out: a workspace has no one branch"
_AS_A_CHECK = "a check, which `workspace checks` runs in every project"
_AS_A_TASK = "a mise task too, which `workspace project run` runs in every project"
_ONE_RELEASE = "a step of one project's release, recording or CI run"
_BEFORE_A_CHECKOUT = "makes the workspace, or a checkout for repo commands to run in"

ONE_SCOPE_ONLY: dict[str, str] = {
    "pull-requests merge-when-green": _ONE_BRANCH,
    "pull-requests watch-ci": _ONE_BRANCH,
    "pull-requests ship": _ONE_BRANCH,
    "pull-requests renovate-dry-run": _AS_A_TASK,
    "commits lint": _AS_A_CHECK,
    "checks mise-tasks": _AS_A_CHECK,
    "docs toc": _AS_A_CHECK,
    "docs depgraph": _AS_A_CHECK,
    "docs cli": _AS_A_CHECK,
    "docs tasks": _AS_A_CHECK,
    "docs lint": _AS_A_CHECK,
    "github-workflows generate": _AS_A_CHECK,
    "github-workflows lint": _AS_A_CHECK,
    "github-workflows checkout-release": _ONE_RELEASE,
    "github-workflows link-report": _ONE_RELEASE,
    "github-workflows retry-scheduled": _ONE_RELEASE,
    "python build": _AS_A_TASK,
    "python reinstall": _AS_A_TASK,
    "python verify-version": _ONE_RELEASE,
    "python dev-version": _ONE_RELEASE,
    "demo record": _ONE_RELEASE,
    "demo upload": _ONE_RELEASE,
    "checkouts init": _BEFORE_A_CHECKOUT,
    "checkouts clone": _BEFORE_A_CHECKOUT,
}
"""The commands one scope has alone, and why the other has no use for its own."""


def _commands(app: typer.Typer) -> set[str]:
    """Return every command people are shown in the scope: `checkouts sync`."""
    return set(_walk(typer.main.get_command(app)))


def _walk(command: object, path: str = "") -> Iterator[str]:
    if not isinstance(command, TyperGroup):
        yield path
        return
    for name, each in command.commands.items():
        if not each.hidden:
            yield from _walk(each, f"{path} {name}".strip())


def test_repo_and_workspace_have_the_same_commands() -> None:
    repo = _commands(repo_scope.app)
    workspace = _commands(workspace_scope.app)
    assert sorted((repo ^ workspace) - ONE_SCOPE_ONLY.keys()) == []


def test_every_exclusion_is_still_in_exactly_one_scope() -> None:
    repo = _commands(repo_scope.app)
    workspace = _commands(workspace_scope.app)
    assert sorted(ONE_SCOPE_ONLY.keys() - (repo ^ workspace)) == []


def test_every_command_is_in_a_group() -> None:
    scopes = (common_scope.app, repo_scope.app, workspace_scope.app)
    commands = {command for scope in scopes for command in _commands(scope)}
    assert sorted(command for command in commands if " " not in command) == []
