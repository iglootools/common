"""Read, from a checkout and from GitHub, what sync decides from."""

from pathlib import Path

from iglootools.checkouts.sync.plan import SyncFacts
from iglootools.foundation.process import Run, capture
from iglootools.pullrequests import prune
from iglootools.services.github.client import GitHub
from iglootools.services.github.repositories import OrganizationRepository
from iglootools.tools.git import agentworktrees, local, worktree


def read_facts(
    path: Path,
    repository: OrganizationRepository,
    github: GitHub,
    *,
    fast_forward: bool,
    run: Run = capture,
) -> SyncFacts:
    """
    Read what sync decides from, in the checkout at *path* and on GitHub.

    Changes nothing. Raises GitStepError when git cannot answer, GitHubError when
    GitHub cannot.
    """
    base = repository.default_branch
    default_branch, branches = prune.gather(
        github,
        repository.repository,
        local.local_branches(path, run=run),
    )
    branches = prune.count_local_work(path, default_branch, branches, run=run)
    return SyncFacts(
        name=repository.name,
        path=path,
        base=base,
        decisions=prune.plan(branches, default_branch),
        current=local.git(path, "branch", "--show-current", run=run).strip(),
        head=local.git(path, "rev-parse", "--short", "HEAD", run=run).strip(),
        clean=not local.git(path, "status", "--porcelain", run=run).strip(),
        base_state=worktree.read_base_state(path, base, run=run)
        if fast_forward
        else None,
        agent_worktrees=agentworktrees.gather_worktrees(path, base, run=run),
        has_mise_toml=pins_tools(path),
    )


def pins_tools(path: Path) -> bool:
    """Tell whether the checkout at *path* has a mise.toml, so tools to install."""
    return (path / "mise.toml").is_file()
