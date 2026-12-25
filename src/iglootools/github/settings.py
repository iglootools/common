"""
The GitHub settings every iglootools repository shares: read, compared and applied.

These settings live outside the repository's files, so nothing reviews them, and a
repository recreated from its contents comes back without them. This module is their one
definition: guidelines/project-setup/repository.md and dependency-automation.md say what
each is for, and `iglootools repo github-settings` and `workspace github-settings` apply
them. What differs between repositories is read from the repository itself rather than
configured: whether it is private, the jobs its preflight workflow has, whether it
regenerates mise.lock, and the release tag prefixes its pyproject.toml declares.

Reading decides, for each setting, the requests that would bring it in line; applying
sends them. A setting GitHub cannot have here, such as a ruleset on a private repository
on the free plan, is unavailable rather than wrong. Settings that hold a secret, and the
organization's apps, are only checked: they are set up by hand, once.
"""

import json
import shlex
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import cast

from iglootools.github.client import API_VERSION, GitHub, GitHubError, Json, Repository
from iglootools.github.contents import read_text
from iglootools.project import GitHubSettings, ProjectError, parse_github_settings

ACTIONS_INTEGRATION_ID = 15368
"""GitHub Actions' app id: a required check reported by any other app does not count."""

PREFLIGHT_WORKFLOW = ".github/workflows/preflight.yml"
LOCK_WORKFLOW = ".github/workflows/renovate-mise-lock.yml"
PYPROJECT = "pyproject.toml"

REQUIRED_JOBS = ("preflight", "build")
"""The jobs of preflight.yml that the default branch requires, each one it has."""

LOCK_SECRETS = ("RENOVATE_LOCK_APP_CLIENT_ID", "RENOVATE_LOCK_APP_PRIVATE_KEY")
"""The secrets renovate-mise-lock.yml pushes the regenerated lock with."""

RENOVATE_APP = "renovate"
LOCK_APP = "iglootools-renovate-lock"


class SettingKind(StrEnum):
    """One shared setting of a repository, in the order they are applied."""

    MAIN_RULESET = "main-ruleset"
    RELEASE_TAG_RULESET = "release-tag-ruleset"
    VULNERABILITY_ALERTS = "vulnerability-alerts"
    SECURITY_UPDATES = "security-updates"
    PRIVATE_VULNERABILITY_REPORTING = "private-vulnerability-reporting"
    SECRET_SCANNING = "secret-scanning"  # noqa: S105 - a setting's name, not a secret
    WORKFLOW_TOKEN = "workflow-token"  # noqa: S105 - a setting's name, not a secret
    RENOVATE_LOCK_SECRETS = "renovate-lock-secrets"


class SettingState(StrEnum):
    """How a repository's setting compares with the shared one."""

    OK = "ok"
    DRIFT = "drift"
    """Differs, or is missing; the check's requests, when it has any, fix it."""
    UNAVAILABLE = "unavailable"
    """GitHub offers it nowhere this repository can have it; nothing to do."""
    NOT_USED = "not-used"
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
    """

    kind: SettingKind
    state: SettingState
    differences: tuple[str, ...] = ()
    fix: tuple[Request, ...] = ()
    unprotected: tuple[str, ...] = ()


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


class OrganizationCheckKind(StrEnum):
    """One organization-wide fact the shared workflows rely on."""

    RENOVATE_APP = "renovate-app"
    RENOVATE_LOCK_APP = "renovate-lock-app"


@dataclass(frozen=True)
class OrganizationCheck:
    """
    An organization-wide fact, checked.

    When it fails, *wrong* names what is off: the repositories the app is installed on
    (`selected`), or `missing`. *error* is GitHub's refusal instead when it would not
    say, which needs an organization owner's token. Whether the lock secrets reach a
    repository is checked with the repository, as `renovate-lock-secrets`.
    """

    kind: OrganizationCheckKind
    passed: bool
    wrong: tuple[str, ...] = ()
    error: GitHubError | None = None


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
    rulesets = _rulesets(github, repository) if facts.rulesets_available else []
    return [
        _ruleset_check(
            SettingKind.MAIN_RULESET,
            repository,
            rulesets,
            facts,
            build_main_ruleset(facts.required_checks),
        ),
        _ruleset_check(
            SettingKind.RELEASE_TAG_RULESET,
            repository,
            rulesets,
            facts,
            build_release_tag_ruleset(facts.settings.release_tag_prefixes),
        ),
        _vulnerability_alerts(github, repository),
        _security_updates(github, repository),
        _private_vulnerability_reporting(github, repository, facts),
        check_secret_scanning(repository, facts),
        _workflow_token(github, repository),
        _lock_secrets(github, repository, facts),
    ]


def build_main_ruleset(required_checks: Sequence[str]) -> dict[str, Json]:
    """
    Return the default branch's ruleset, as GitHub's API takes it.

    No deletion, no force-push, changes only through a pull request merged with a merge
    commit, and *required_checks* green first, reported by GitHub Actions.
    """
    status_checks: list[Json] = (
        [
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [
                        {"context": check, "integration_id": ACTIONS_INTEGRATION_ID}
                        for check in required_checks
                    ],
                },
            },
        ]
        if required_checks
        else []
    )
    return {
        "name": "main",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 0,
                    "dismiss_stale_reviews_on_push": False,
                    "require_code_owner_review": False,
                    "require_last_push_approval": False,
                    "required_review_thread_resolution": False,
                    "allowed_merge_methods": ["merge"],
                },
            },
            *status_checks,
        ],
    }


def build_release_tag_ruleset(prefixes: Sequence[str]) -> dict[str, Json]:
    """Return the release tags' ruleset: no tag under *prefixes* deleted or moved."""
    return {
        "name": "release tags",
        "target": "tag",
        "enforcement": "active",
        "conditions": {
            "ref_name": {
                "include": [f"refs/tags/{prefix}*" for prefix in prefixes],
                "exclude": [],
            },
        },
        "rules": [{"type": "deletion"}, {"type": "update"}],
    }


def compare_ruleset(live: Mapping[str, Json], wanted: Mapping[str, Json]) -> list[str]:
    """
    Name the parts of the *live* ruleset that differ from *wanted*.

    Compares only what *wanted* sets: a parameter GitHub adds with its own default is
    not a difference. A rule type missing on either side is.
    """
    live_rules = {rule["type"]: rule.get("parameters", {}) for rule in live["rules"]}
    wanted_rules = {
        rule["type"]: rule.get("parameters", {}) for rule in wanted["rules"]
    }
    return [
        *(
            key
            for key in ("target", "enforcement", "conditions")
            if _normalized(live.get(key)) != _normalized(wanted[key])
        ),
        *(
            f"rules.{kind}"
            for kind in sorted(live_rules.keys() | wanted_rules.keys())
            if kind not in live_rules
            or kind not in wanted_rules
            or any(
                _normalized(live_rules[kind].get(key)) != _normalized(value)
                for key, value in wanted_rules[kind].items()
            )
        ),
    ]


def dropped_refs(
    live: Mapping[str, Json],
    wanted: Mapping[str, Json],
) -> tuple[str, ...]:
    """
    Return the ref patterns the *live* ruleset covers and *wanted* does not.

    Replacing *live* with *wanted* stops protecting them. A settings change not yet on
    the default branch causes it, since the command reads the settings from there.
    """
    return tuple(
        sorted(set(_included_refs(live)) - set(_included_refs(wanted))),
    )


def _included_refs(ruleset: Mapping[str, Json]) -> list[str]:
    conditions = cast("dict[str, Json]", ruleset.get("conditions") or {})
    ref_name = cast("dict[str, Json]", conditions.get("ref_name") or {})
    return cast("list[str]", ref_name.get("include") or [])


def _normalized(value: Json) -> Json:
    """Return *value* with its lists sorted, so a reordered list is no difference."""
    match value:
        case dict():
            mapping = cast("dict[str, Json]", value)
            return {key: _normalized(item) for key, item in mapping.items()}
        case list():
            items = cast("list[Json]", value)
            return sorted((_normalized(item) for item in items), key=repr)
        case _:
            return value


def _rulesets(github: GitHub, repository: Repository) -> list[dict[str, Json]]:
    # The repository's own rulesets: one inherited from the organization is not
    # changed through the repository, and the free plan has none anyway.
    listed = github.get_all(f"/repos/{repository.slug}/rulesets?includes_parents=false")
    return [github.get(f"/repos/{repository.slug}/rulesets/{r['id']}") for r in listed]


def _ruleset_check(
    kind: SettingKind,
    repository: Repository,
    rulesets: Sequence[Mapping[str, Json]],
    facts: RepositoryFacts,
    wanted: dict[str, Json],
) -> SettingCheck:
    if not facts.rulesets_available:
        return SettingCheck(kind, SettingState.UNAVAILABLE)
    path = f"/repos/{repository.slug}/rulesets"
    live = next(
        (
            ruleset
            for ruleset in rulesets
            if ruleset["name"] == wanted["name"]
            and ruleset["target"] == wanted["target"]
        ),
        None,
    )
    if live is None:
        return SettingCheck(
            kind,
            SettingState.DRIFT,
            ("missing",),
            (Request("POST", path, wanted),),
        )
    differences = compare_ruleset(live, wanted)
    return (
        SettingCheck(
            kind,
            SettingState.DRIFT,
            tuple(differences),
            (Request("PUT", f"{path}/{live['id']}", wanted),),
            dropped_refs(live, wanted),
        )
        if differences
        else SettingCheck(kind, SettingState.OK)
    )


def _vulnerability_alerts(github: GitHub, repository: Repository) -> SettingCheck:
    path = f"/repos/{repository.slug}/vulnerability-alerts"
    try:
        github.get(path)
    except GitHubError as error:
        if error.status != HTTPStatus.NOT_FOUND:
            raise
        return SettingCheck(
            SettingKind.VULNERABILITY_ALERTS,
            SettingState.DRIFT,
            ("off",),
            (Request("PUT", path),),
        )
    return SettingCheck(SettingKind.VULNERABILITY_ALERTS, SettingState.OK)


def _enabled_check(github: GitHub, kind: SettingKind, path: str) -> SettingCheck:
    if github.get(path).get("enabled"):
        return SettingCheck(kind, SettingState.OK)
    return SettingCheck(kind, SettingState.DRIFT, ("off",), (Request("PUT", path),))


def _security_updates(github: GitHub, repository: Repository) -> SettingCheck:
    return _enabled_check(
        github,
        SettingKind.SECURITY_UPDATES,
        f"/repos/{repository.slug}/automated-security-fixes",
    )


def _private_vulnerability_reporting(
    github: GitHub,
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    if facts.private:
        return SettingCheck(
            SettingKind.PRIVATE_VULNERABILITY_REPORTING,
            SettingState.UNAVAILABLE,
        )
    return _enabled_check(
        github,
        SettingKind.PRIVATE_VULNERABILITY_REPORTING,
        f"/repos/{repository.slug}/private-vulnerability-reporting",
    )


SECRET_SCANNING = ("secret_scanning", "secret_scanning_push_protection")
"""
The `security_and_analysis` features that keep a secret out of the repository.

Secret scanning reports a secret already pushed; push protection refuses a push that
holds one (cross-cutting-concerns/security.md › Keep secrets out of logs, output
and history).
"""


def check_secret_scanning(
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    """
    Compare secret scanning and its push protection with what every repository has.

    A feature GitHub does not list for the repository, as for a private one without
    the code security product, is unavailable rather than off.
    """
    features = facts.security_and_analysis or {}
    offered = [name for name in SECRET_SCANNING if name in features]
    if not offered:
        return SettingCheck(SettingKind.SECRET_SCANNING, SettingState.UNAVAILABLE)
    off = tuple(
        name
        for name in offered
        if cast("Mapping[str, Json]", features[name]).get("status") != "enabled"
    )
    if not off:
        return SettingCheck(SettingKind.SECRET_SCANNING, SettingState.OK)
    return SettingCheck(
        SettingKind.SECRET_SCANNING,
        SettingState.DRIFT,
        off,
        (
            Request(
                "PATCH",
                f"/repos/{repository.slug}",
                {
                    "security_and_analysis": {
                        name: {"status": "enabled"} for name in off
                    },
                },
            ),
        ),
    )


WORKFLOW_TOKEN = {
    "default_workflow_permissions": "read",
    "can_approve_pull_request_reviews": False,
}
"""The default workflow token: read-only, and unable to approve a pull request."""


def _workflow_token(github: GitHub, repository: Repository) -> SettingCheck:
    path = f"/repos/{repository.slug}/actions/permissions/workflow"
    live = github.get(path)
    differences = tuple(
        key for key, value in WORKFLOW_TOKEN.items() if live.get(key) != value
    )
    return (
        SettingCheck(
            SettingKind.WORKFLOW_TOKEN,
            SettingState.DRIFT,
            differences,
            (Request("PUT", path, WORKFLOW_TOKEN),),
        )
        if differences
        else SettingCheck(SettingKind.WORKFLOW_TOKEN, SettingState.OK)
    )


def _lock_secrets(
    github: GitHub,
    repository: Repository,
    facts: RepositoryFacts,
) -> SettingCheck:
    if not facts.regenerates_mise_lock:
        return SettingCheck(SettingKind.RENOVATE_LOCK_SECRETS, SettingState.NOT_USED)
    reached = {
        secret["name"]
        for path in ("actions/organization-secrets", "actions/secrets")
        for secret in github.get(f"/repos/{repository.slug}/{path}")["secrets"]
    }
    missing = tuple(name for name in LOCK_SECRETS if name not in reached)
    return (
        SettingCheck(SettingKind.RENOVATE_LOCK_SECRETS, SettingState.DRIFT, missing)
        if missing
        else SettingCheck(SettingKind.RENOVATE_LOCK_SECRETS, SettingState.OK)
    )


def apply_fixes(github: GitHub, checks: Sequence[SettingCheck]) -> None:
    """
    Send every check's fix, in order: each request sets a setting outright.

    Every request is idempotent, so a run that fails partway is finished by running
    again. Raises GitHubError at the first request GitHub refuses.
    """
    for check in checks:
        for request in check.fix:
            github.request(request.method, request.path, request.body)


def gh_command(request: Request) -> str:
    """
    Return the `gh api` command that sends *request*, as apply_fixes() would.

    A body goes on standard input through a here-document, so the command pastes
    into a shell as it is, and its JSON needs no quoting.
    """
    command = shlex.join(
        [
            "gh",
            "api",
            "--method",
            request.method,
            "-H",
            f"X-GitHub-Api-Version: {API_VERSION}",
            request.path.removeprefix("/"),
        ],
    )
    if request.body is None:
        return command
    body = json.dumps(request.body, indent=2)
    return f"{command} --input - <<'JSON'\n{body}\nJSON"


def check_organization(github: GitHub, organization: str) -> list[OrganizationCheck]:
    """
    Check the organization's Renovate apps, as the shared workflows need them.

    Both installed on every repository, so a new one is covered without another step.
    Never raises for a call GitHub refuses: each check fails, saying why.
    """
    kinds = (
        (OrganizationCheckKind.RENOVATE_APP, RENOVATE_APP),
        (OrganizationCheckKind.RENOVATE_LOCK_APP, LOCK_APP),
    )
    try:
        installations = github.get(f"/orgs/{organization}/installations")
    except GitHubError as error:
        return [OrganizationCheck(kind, passed=False, error=error) for kind, _ in kinds]
    selection_by_app = {
        found["app_slug"]: found["repository_selection"]
        for found in installations["installations"]
    }
    return [_installed(kind, app, selection_by_app) for kind, app in kinds]


def _installed(
    kind: OrganizationCheckKind,
    app: str,
    selection_by_app: Mapping[str, str],
) -> OrganizationCheck:
    match selection_by_app.get(app, "missing"):
        case "all":
            return OrganizationCheck(kind, passed=True)
        case selection:
            return OrganizationCheck(kind, passed=False, wrong=(selection,))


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
