"""Read what decides a repository's shared settings, from GitHub."""

from pathlib import Path

from iglootools.projectfacts.metadata import parse_github_settings
from iglootools.services.github.client import GitHub, Repository
from iglootools.services.github.contents import read_text
from iglootools.standards.githubsettings.model import RepositoryFacts

PREFLIGHT_WORKFLOW = ".github/workflows/preflight.yml"


LOCK_WORKFLOW = ".github/workflows/renovate-mise-lock.yml"


PYPROJECT = "pyproject.toml"


REQUIRED_JOBS = ("preflight", "build")
"""The jobs of preflight.yml that the default branch requires, each one it has."""


def read_facts(github: GitHub, repository: Repository) -> RepositoryFacts:
    """
    Read what decides *repository*'s shared settings, from its default branch.

    Raises GitHubError when GitHub cannot be asked, and ProjectError, or
    tomllib.TOMLDecodeError, when its pyproject.toml cannot be read.
    """
    found = github.get(f"/repos/{repository.slug}")
    private = bool(found["private"])
    plan = github.get(f"/orgs/{repository.owner}").get("plan", {}).get("name")
    preflight = read_text(github, repository, PREFLIGHT_WORKFLOW) or ""
    pyproject = read_text(github, repository, PYPROJECT) or ""
    return RepositoryFacts(
        private=private,
        rulesets_available=not private or plan not in (None, "free"),
        required_checks=tuple(
            job for job in REQUIRED_JOBS if job in parse_job_names(preflight)
        ),
        regenerates_mise_lock=read_text(github, repository, LOCK_WORKFLOW) is not None,
        settings=parse_github_settings(
            pyproject,
            Path(repository.slug) / PYPROJECT,
        ),
        security_and_analysis=found.get("security_and_analysis"),
    )


def parse_job_names(workflow: str) -> frozenset[str]:
    """
    Return the ids of the jobs a workflow file declares, from its text.

    Reads the keys indented two spaces under the top-level `jobs:`, as dprint formats
    every workflow; enough to tell whether a job exists, without a YAML parser.
    """
    lines = workflow.splitlines()
    start = next((i for i, line in enumerate(lines) if line.rstrip() == "jobs:"), None)
    if start is None:
        return frozenset()
    body = lines[start + 1 :]
    end = next(
        (i for i, line in enumerate(body) if line and not line[0].isspace()),
        len(body),
    )
    return frozenset(
        line.strip().removesuffix(":")
        for line in body[:end]
        if line.startswith("  ")
        and not line.startswith("   ")
        and line.rstrip().endswith(":")
        and not line.lstrip().startswith("#")
    )
