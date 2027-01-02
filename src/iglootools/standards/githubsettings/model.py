"""A repository's shared settings, and how each one compares."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto

from iglootools.projectfacts.metadata import GitHubSettings
from iglootools.services.github.client import Json


class SettingKind(StrEnum):
    """One shared setting of a repository, in the order they are applied."""

    MAIN_RULESET = auto()
    RELEASE_TAG_RULESET = auto()
    VULNERABILITY_ALERTS = auto()
    SECURITY_UPDATES = auto()
    PRIVATE_VULNERABILITY_REPORTING = auto()
    SECRET_SCANNING = auto()
    WORKFLOW_TOKEN = auto()
    RENOVATE_LOCK_SECRETS = auto()
    PUBLIC_IMAGES = auto()


class SettingState(StrEnum):
    """How a repository's setting compares with the shared one."""

    OK = auto()
    DRIFT = auto()
    """Differs, or is missing; the check's requests, when it has any, fix it."""
    UNAVAILABLE = auto()
    """GitHub offers it nowhere this repository can have it; nothing to do."""
    NOT_USED = auto()
    """The repository has nothing that needs it."""


@dataclass(frozen=True)
class Request:
    """A call to GitHub's API that changes a setting."""

    method: str
    path: str
    body: Json = None


@dataclass(frozen=True)
class SettingCheck:
    """
    A setting of one repository, compared with the shared one.

    *differences* names what differs, such as `missing` or a ruleset's `rules`;
    *fix* is what applying sends, in order. A drift with no fix is set by hand.
    *unprotected* names the refs a ruleset covers that its fix would stop covering.
    *pages* are where on GitHub to set one that is set by hand, when it has a page.
    """

    kind: SettingKind
    state: SettingState
    differences: tuple[str, ...] = ()
    fix: tuple[Request, ...] = ()
    unprotected: tuple[str, ...] = ()
    pages: tuple[str, ...] = ()


@dataclass(frozen=True)
class RepositoryFacts:
    """What decides a repository's shared settings, read from GitHub."""

    private: bool
    rulesets_available: bool
    required_checks: tuple[str, ...]
    """The checks the default branch requires; none drops the rule."""
    regenerates_mise_lock: bool
    settings: GitHubSettings
    security_and_analysis: Mapping[str, Json] | None = None
    """The repository's `security_and_analysis`, None when GitHub gives none."""
