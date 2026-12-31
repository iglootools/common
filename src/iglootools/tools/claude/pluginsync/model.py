"""What syncing the plugins reads, decides and reports."""

from dataclasses import dataclass, field
from enum import StrEnum, auto

from iglootools.tools.claude.plugin import PluginError


class PluginAction(StrEnum):
    """What a project's plugin needed: an update, or a first install."""

    UPDATE = auto()
    INSTALL = auto()


class PluginStepProblemKind(StrEnum):
    """Why one plugin of one project did not end up installed and enabled."""

    COMMAND_FAILED = auto()
    NOT_LISTED = auto()
    NOT_ENABLED = auto()


@dataclass(frozen=True)
class PluginStepProblem:
    """
    Why one plugin did not end up installed and enabled.

    *output* is what `claude plugin <action>` printed when it failed.
    """

    kind: PluginStepProblemKind
    output: str = ""


@dataclass(frozen=True)
class PluginStep:
    """
    One plugin of one project: what it needed, the version it ended on, any failure.

    *version* is None in a dry run, or when it could not be read back. *problem* is
    why the plugin is not installed and enabled, or the error that kept its project's
    installs from being listed.
    """

    project: str
    plugin: str
    action: PluginAction
    version: str | None = None
    problem: PluginStepProblem | PluginError | None = None


class PluginSyncProblemKind(StrEnum):
    """What went wrong in syncing the plugins, beyond any one plugin."""

    NO_CLAUDE = auto()
    UNREADABLE_SETTINGS = auto()
    UNDECLARED_MARKETPLACE = auto()
    MARKETPLACE_NOT_ADDED = auto()
    MARKETPLACE_NOT_REFRESHED = auto()


@dataclass(frozen=True)
class PluginSyncProblem:
    """
    What went wrong beyond any one plugin, with the fields its kind uses.

    *name* is the project whose settings could not be read, with the *error*, or the
    marketplace concerned; *output* is what a failed `claude plugin marketplace`
    printed.
    """

    kind: PluginSyncProblemKind
    name: str = ""
    output: str = ""
    error: PluginError | None = None


@dataclass(frozen=True)
class PluginSync:
    """
    What syncing the plugins did, or would do in a dry run, and the *plan* it followed.

    Every project's plugin steps, the problems no single plugin has, and the
    marketplaces added. *user_scoped* lists the plugins installed at user scope that
    each project should install for itself: against the conventions, but breaking
    nothing.
    """

    steps: list[PluginStep]
    problems: list[PluginSyncProblem | PluginError]
    added: list[str] = field(default_factory=list[str])
    user_scoped: list[str] = field(default_factory=list[str])
    plan: PluginPlan | None = None


@dataclass(frozen=True)
class PluginFacts:
    """
    What syncing the plugins reads before it decides anything.

    *projects* names the projects in order. *enabled* lists the plugins each readable
    project enables, and *installed* those installed for it at project scope, by
    project name; *unreadable* is each project whose settings could not be read.
    *known* are the marketplaces this machine has, *declared* where the projects say
    each one is, and *user_scoped* the project plugins installed at user scope.
    """

    projects: list[str]
    enabled: dict[str, list[str]]
    installed: dict[str, set[str]]
    unreadable: list[PluginSyncProblem]
    known: set[str]
    declared: dict[str, str]
    user_scoped: list[str]


@dataclass(frozen=True)
class PluginPlan:
    """
    What syncing the plugins will do, decided before it runs anything.

    *to_add* maps each marketplace to add to its declared source, and *to_refresh*
    lists the ones to refresh. *steps* are every project's plugins to update or
    install, in turn. *problems* are what the plan found and leaves alone, and
    *user_scoped* the plugins installed at user scope.
    """

    to_add: dict[str, str]
    to_refresh: list[str]
    steps: list[PluginStep]
    problems: list[PluginSyncProblem]
    user_scoped: list[str]
