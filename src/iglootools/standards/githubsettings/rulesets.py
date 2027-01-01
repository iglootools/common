"""Build the rulesets every repository shares, and compare them."""

from collections.abc import Mapping, Sequence
from typing import cast

from iglootools.services.github.client import GitHub, Json, Repository
from iglootools.standards.githubsettings.model import (
    RepositoryFacts,
    Request,
    SettingCheck,
    SettingKind,
    SettingState,
)

ACTIONS_INTEGRATION_ID = 15368
"""GitHub Actions' app id: a required check reported by any other app does not count."""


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


def fetch_rulesets(github: GitHub, repository: Repository) -> list[dict[str, Json]]:
    """Return the repository's own rulesets, in full."""
    # The repository's own rulesets: one inherited from the organization is not
    # changed through the repository, and the free plan has none anyway.
    listed = github.get_all(f"/repos/{repository.slug}/rulesets?includes_parents=false")
    return [github.get(f"/repos/{repository.slug}/rulesets/{r['id']}") for r in listed]


def check_ruleset(
    kind: SettingKind,
    repository: Repository,
    rulesets: Sequence[Mapping[str, Json]],
    facts: RepositoryFacts,
    wanted: dict[str, Json],
) -> SettingCheck:
    """Compare the live ruleset with *wanted*."""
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
