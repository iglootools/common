"""
`iglootools repo` and `iglootools workspace` offer the same subcommands.

docs/internals.md › Give repo and workspace the same subcommands.
"""

import typer
from typer.core import TyperGroup

from iglootools.repo import cli as repo_cli
from iglootools.workspace import cli as workspace_cli

ONE_SCOPE_ONLY: dict[str, str] = {
    "merge-when-green": (
        "merges the pull request of the branch checked out: a workspace has no one"
        " branch, and merging every project's pull requests at once is no one change"
    ),
    "watch-ci": (
        "waits for the checks of one pull request, after a push to its branch: a"
        " workspace has no one branch"
    ),
    "ship": (
        "ships the commits checked out through one pull request: a workspace has no"
        " one branch, and each project's commits are a change of their own"
    ),
    "init": (
        "creates the workspace itself; a repository becomes part of one by being"
        " cloned into it"
    ),
    "lint-commits": (
        "checks the commits of the branch checked out, before its pull request: a"
        " workspace has no one branch, and each project's lint task runs it already"
    ),
    "mise-tasks": (
        "generates the mise tasks of the checkout at hand; `workspace gen mise-tasks`"
        " runs it, as the mise task of the same name, in every project"
    ),
    "renovate-dry-run": (
        "previews what the renovate.json of the checkout at hand proposes; `workspace"
        " run renovate-dry-run` runs it, as the mise task of the same name, in every"
        " project"
    ),
    "clone": (
        "clones the organization's repositories into the workspace; a single"
        " repository is cloned with git, before any repo command can run in it"
    ),
}
"""Each subcommand only one of the two groups has, and why the other lacks it."""


def _subcommands(app: typer.Typer) -> set[str]:
    group = typer.main.get_command(app)
    assert isinstance(group, TyperGroup)
    return {name for name, command in group.commands.items() if not command.hidden}


def test_repo_and_workspace_have_the_same_subcommands() -> None:
    repo = _subcommands(repo_cli.app)
    workspace = _subcommands(workspace_cli.app)
    assert sorted((repo ^ workspace) - ONE_SCOPE_ONLY.keys()) == []


def test_every_exclusion_is_still_in_exactly_one_group() -> None:
    repo = _subcommands(repo_cli.app)
    workspace = _subcommands(workspace_cli.app)
    assert sorted(ONE_SCOPE_ONLY.keys() - (repo ^ workspace)) == []
