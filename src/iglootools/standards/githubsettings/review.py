"""Compare every shared setting of a repository, or say why it cannot be read."""

import tomllib
from dataclasses import dataclass

from iglootools.projectfacts.errors import ProjectError
from iglootools.services.github.client import GitHub, GitHubError, Repository
from iglootools.standards.githubsettings.facts import read_facts
from iglootools.standards.githubsettings.features import (
    check_lock_secrets,
    check_private_vulnerability_reporting,
    check_public_images,
    check_secret_scanning,
    check_security_updates,
    check_vulnerability_alerts,
    check_workflow_token,
)
from iglootools.standards.githubsettings.model import (
    RepositoryFacts,
    SettingCheck,
    SettingKind,
    SettingState,
)
from iglootools.standards.githubsettings.rulesets import (
    build_main_ruleset,
    build_release_tag_ruleset,
    check_ruleset,
    fetch_rulesets,
)


def check_settings(
    github: GitHub,
    repository: Repository,
    facts: RepositoryFacts,
) -> list[SettingCheck]:
    """
    Compare each of *repository*'s shared settings with what *facts* call for.

    Raises GitHubError when a setting cannot be read: the token needs admin on the
    repository.
    """
    rulesets = fetch_rulesets(github, repository) if facts.rulesets_available else []
    return [
        check_ruleset(
            SettingKind.MAIN_RULESET,
            repository,
            rulesets,
            facts,
            build_main_ruleset(facts.required_checks),
        ),
        check_ruleset(
            SettingKind.RELEASE_TAG_RULESET,
            repository,
            rulesets,
            facts,
            build_release_tag_ruleset(facts.settings.release_tag_prefixes),
        ),
        check_vulnerability_alerts(github, repository),
        check_security_updates(github, repository),
        check_private_vulnerability_reporting(github, repository, facts),
        check_secret_scanning(repository, facts),
        check_workflow_token(github, repository),
        check_lock_secrets(github, repository, facts),
        check_public_images(github, repository, facts),
    ]


type ReadError = GitHubError | ProjectError | tomllib.TOMLDecodeError
"""What stops a repository's settings from being read: GitHub, or its pyproject.toml."""


@dataclass(frozen=True)
class RepositorySettings:
    """
    One repository's shared settings, compared: *checks*, or *error* if unreadable.

    *error* is the error that stopped the reading, kept as raised.
    """

    repository: Repository
    checks: tuple[SettingCheck, ...] = ()
    error: ReadError | None = None

    @property
    def fixes(self) -> tuple[SettingCheck, ...]:
        """Return the checks applying would change, in order."""
        return tuple(check for check in self.checks if check.fix)

    @property
    def in_place(self) -> bool:
        """Tell whether it was read and every setting it can have is as shared."""
        return self.error is None and all(
            check.state is not SettingState.DRIFT for check in self.checks
        )


def review(github: GitHub, repository: Repository) -> RepositorySettings:
    """
    Read *repository*'s facts and compare its shared settings with them.

    Never raises for what stops the reading: a call GitHub refuses, or a pyproject.toml
    that cannot be read, is returned as the result's error.
    """
    try:
        facts = read_facts(github, repository)
        return RepositorySettings(
            repository,
            tuple(check_settings(github, repository, facts)),
        )
    except (GitHubError, ProjectError, tomllib.TOMLDecodeError) as error:
        return RepositorySettings(repository, error=error)
