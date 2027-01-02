import base64
import json
import shlex
from collections.abc import Mapping
from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.cliwiring.console import OutputFormat
from iglootools.projectfacts.errors import ProjectError
from iglootools.projectfacts.metadata import GitHubSettings, parse_github_settings
from iglootools.services.github.client import (
    GitHub,
    GitHubError,
    GitHubErrorKind,
    Json,
    Repository,
)
from iglootools.standards.githubsettings import (
    applying,
    facts,
    features,
    model,
    organization,
    review,
    rulesets as settings_rulesets,
)
from iglootools.standards.githubsettings.cli import settingsreview
from iglootools.standards.githubsettings.model import Request, SettingKind, SettingState
from iglootools.standards.githubsettings.organization import OrganizationCheckKind
from tests.conftest import UnexpectedCallError

REPO = Repository("iglootools", "nbkp")
BASE = "https://api.github.com"

PREFLIGHT = dedent("""\
    name: preflight
    on: push
    jobs:
      preflight:
        runs-on: ubuntu-latest
        steps:
          - run: mise run ci-preflight
      build:
        # builds the wheel
        runs-on: ubuntu-latest
    """)

PYPROJECT = dedent("""\
    [project]
    name = "nbkp"

    [tool.iglootools.github]
    release-tag-prefixes = ["v", "nbkp--v"]
    public-images = ["nbkp-demo"]
    """)

DEMO_IMAGE = "https://ghcr.io/token?scope=repository:iglootools/nbkp-demo:pull"


def _file(text: str) -> dict[str, str]:
    return {"content": base64.b64encode(text.encode()).decode()}


class FakeGitHub:
    """Answers GETs from *answers* by path, a status alone for an empty reply."""

    def __init__(self, answers: Mapping[str, Json]) -> None:
        self.answers = answers
        self.sent: list[Request] = []

    def __call__(
        self,
        method: str,
        url: str,
        _headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        path = url.removeprefix(BASE)
        if method != "GET":
            self.sent.append(
                Request(method, path, json.loads(body) if body is not None else None),
            )
            return 204, b""
        if path not in self.answers:
            raise UnexpectedCallError(path)
        match self.answers[path]:
            case int(status):
                return status, b"" if status < 400 else b'{"message": "Not Found"}'
            case answer:
                return 200, json.dumps(answer).encode()


def _ruleset(wanted: dict[str, Json], ruleset_id: int) -> dict[str, Json]:
    """Return *wanted* as GitHub reads it back: an id, and parameters it adds."""
    rules: list[Json] = [
        {**rule, "parameters": {**rule["parameters"], "required_reviewers": []}}
        if rule["type"] == "pull_request"
        else rule
        for rule in wanted["rules"]
    ]
    return {**wanted, "id": ruleset_id, "rules": rules, "bypass_actors": []}


def _answers(
    *,
    private: bool = False,
    plan: str = "free",
    preflight: str | None = PREFLIGHT,
    pyproject: str | None = PYPROJECT,
    lock_workflow: bool = True,
    rulesets: tuple[dict[str, Json], ...] | None = None,
    alerts: int = 204,
    security_updates: bool = True,
    reporting: bool = True,
    token: str = "read",
    secrets: tuple[str, ...] = features.LOCK_SECRETS,
    scanning: str | None = "enabled",
    demo_image: int = 200,
) -> dict[str, Json]:
    """Answer every read of a repository whose settings are all in place, by default."""
    slug = f"/repos/{REPO.slug}"
    main = _ruleset(settings_rulesets.build_main_ruleset(("preflight", "build")), 1)
    tags = _ruleset(settings_rulesets.build_release_tag_ruleset(("v", "nbkp--v")), 2)
    found = (main, tags) if rulesets is None else rulesets
    contents = f"{slug}/contents/"
    return {
        slug: {
            "private": private,
            **(
                {
                    "security_and_analysis": {
                        "secret_scanning": {"status": scanning},
                        "secret_scanning_push_protection": {"status": scanning},
                    },
                }
                if scanning is not None
                else {}
            ),
        },
        "/orgs/iglootools": {"plan": {"name": plan}},
        f"{contents}{facts.PREFLIGHT_WORKFLOW}": (
            _file(preflight) if preflight is not None else 404
        ),
        f"{contents}{facts.PYPROJECT}": (
            _file(pyproject) if pyproject is not None else 404
        ),
        f"{contents}{facts.LOCK_WORKFLOW}": _file("name: lock")
        if lock_workflow
        else 404,
        f"{slug}/rulesets?includes_parents=false&per_page=100&page=1": [
            {"id": ruleset["id"]} for ruleset in found
        ],
        **{f"{slug}/rulesets/{ruleset['id']}": ruleset for ruleset in found},
        f"{slug}/vulnerability-alerts": alerts,
        f"{slug}/automated-security-fixes": {"enabled": security_updates},
        f"{slug}/private-vulnerability-reporting": {"enabled": reporting},
        f"{slug}/actions/permissions/workflow": {
            "default_workflow_permissions": token,
            "can_approve_pull_request_reviews": False,
        },
        f"{slug}/actions/organization-secrets": {
            "secrets": [{"name": name} for name in secrets],
        },
        f"{slug}/actions/secrets": {"secrets": []},
        DEMO_IMAGE: demo_image,
    }


def _review(answers: Mapping[str, Json]) -> review.RepositorySettings:
    return review.review(GitHub("t", FakeGitHub(answers)), REPO)


def _check(
    found: review.RepositorySettings,
    kind: SettingKind,
) -> model.SettingCheck:
    return next(check for check in found.checks if check.kind is kind)


class TestParseJobNames:
    def test_the_jobs_under_jobs_are_found_and_their_keys_are_not(self) -> None:
        assert facts.parse_job_names(PREFLIGHT) == {"preflight", "build"}

    def test_a_workflow_without_jobs_has_none(self) -> None:
        assert facts.parse_job_names("name: x\non: push\n") == frozenset()

    def test_a_top_level_key_after_jobs_ends_them(self) -> None:
        workflow = "jobs:\n  preflight:\n    runs-on: x\nenv:\n  build:\n"
        assert facts.parse_job_names(workflow) == {"preflight"}


class TestCompareRuleset:
    WANTED = settings_rulesets.build_main_ruleset(("preflight",))

    def test_a_parameter_github_adds_is_no_difference(self) -> None:
        assert (
            settings_rulesets.compare_ruleset(_ruleset(self.WANTED, 1), self.WANTED)
            == []
        )

    def test_a_reordered_list_is_no_difference(self) -> None:
        wanted = settings_rulesets.build_release_tag_ruleset(("v", "x--v"))
        live = settings_rulesets.build_release_tag_ruleset(("x--v", "v"))
        assert settings_rulesets.compare_ruleset(live, wanted) == []

    def test_a_missing_required_check_is_a_difference(self) -> None:
        wanted = settings_rulesets.build_main_ruleset(("preflight", "build"))
        assert settings_rulesets.compare_ruleset(_ruleset(self.WANTED, 1), wanted) == [
            "rules.required_status_checks",
        ]

    def test_a_rule_the_shared_ruleset_lacks_is_a_difference(self) -> None:
        live = {**self.WANTED, "rules": [*self.WANTED["rules"], {"type": "creation"}]}
        assert settings_rulesets.compare_ruleset(live, self.WANTED) == [
            "rules.creation",
        ]

    def test_no_required_check_drops_the_rule(self) -> None:
        rules = settings_rulesets.build_main_ruleset(())["rules"]
        assert "required_status_checks" not in [rule["type"] for rule in rules]


class TestReview:
    def test_every_setting_in_place_needs_no_fix(self) -> None:
        found = _review(_answers())
        assert found.in_place
        assert found.fixes == ()

    def test_the_required_checks_are_the_preflight_jobs_on_the_default_branch(
        self,
    ) -> None:
        found = _review(_answers(preflight=PREFLIGHT.replace("  build:", "  lint:")))
        check = _check(found, SettingKind.MAIN_RULESET)
        assert check.differences == ("rules.required_status_checks",)
        assert check.fix == (
            Request(
                "PUT",
                f"/repos/{REPO.slug}/rulesets/1",
                settings_rulesets.build_main_ruleset(("preflight",)),
            ),
        )

    def test_a_missing_ruleset_is_created(self) -> None:
        found = _review(_answers(rulesets=()))
        check = _check(found, SettingKind.RELEASE_TAG_RULESET)
        assert check.differences == ("missing",)
        assert check.fix == (
            Request(
                "POST",
                f"/repos/{REPO.slug}/rulesets",
                settings_rulesets.build_release_tag_ruleset(("v", "nbkp--v")),
            ),
        )

    def test_the_release_tag_prefixes_default_to_v(self) -> None:
        found = _review(_answers(pyproject=None))
        assert _check(found, SettingKind.RELEASE_TAG_RULESET).differences == (
            "conditions",
        )

    def test_a_prefix_the_default_branch_lacks_is_one_the_fix_unprotects(
        self,
    ) -> None:
        found = _review(_answers(pyproject=None))
        assert _check(found, SettingKind.RELEASE_TAG_RULESET).unprotected == (
            "refs/tags/nbkp--v*",
        )

    def test_adding_a_prefix_unprotects_nothing(self) -> None:
        tags = _ruleset(settings_rulesets.build_release_tag_ruleset(("v",)), 2)
        main = _ruleset(settings_rulesets.build_main_ruleset(("preflight", "build")), 1)
        found = _review(_answers(rulesets=(main, tags)))
        check = _check(found, SettingKind.RELEASE_TAG_RULESET)
        assert check.differences == ("conditions",)
        assert check.unprotected == ()

    def test_a_private_repository_on_the_free_plan_has_no_rulesets(self) -> None:
        found = _review(_answers(private=True, rulesets=()))
        states = {check.kind: check.state for check in found.checks}
        assert states[SettingKind.MAIN_RULESET] is SettingState.UNAVAILABLE
        assert states[SettingKind.RELEASE_TAG_RULESET] is SettingState.UNAVAILABLE
        assert (
            states[SettingKind.PRIVATE_VULNERABILITY_REPORTING]
            is SettingState.UNAVAILABLE
        )
        assert found.in_place

    def test_a_private_repository_on_a_paid_plan_has_rulesets(self) -> None:
        found = _review(_answers(private=True, plan="team", rulesets=()))
        assert _check(found, SettingKind.MAIN_RULESET).state is SettingState.DRIFT

    def test_alerts_off_are_turned_on(self) -> None:
        check = _check(_review(_answers(alerts=404)), SettingKind.VULNERABILITY_ALERTS)
        assert check.fix == (
            Request("PUT", f"/repos/{REPO.slug}/vulnerability-alerts"),
        )

    def test_a_writable_token_is_made_read_only(self) -> None:
        check = _check(_review(_answers(token="write")), SettingKind.WORKFLOW_TOKEN)
        assert check.differences == ("default_workflow_permissions",)
        assert check.fix[0].body == features.WORKFLOW_TOKEN

    def test_missing_lock_secrets_are_left_to_be_set_by_hand(self) -> None:
        found = _review(_answers(secrets=("RENOVATE_LOCK_APP_CLIENT_ID",)))
        check = _check(found, SettingKind.RENOVATE_LOCK_SECRETS)
        assert check.differences == ("RENOVATE_LOCK_APP_PRIVATE_KEY",)
        assert check.fix == ()
        assert not found.in_place

    def test_lock_secrets_are_not_used_without_the_lock_workflow(self) -> None:
        found = _review(_answers(lock_workflow=False, secrets=()))
        assert (
            _check(found, SettingKind.RENOVATE_LOCK_SECRETS).state
            is SettingState.NOT_USED
        )

    def test_a_refused_read_is_the_repository_problem(self) -> None:
        answers = {**_answers(), "/orgs/iglootools": 403}
        found = review.review(GitHub("t", FakeGitHub(answers)), REPO)
        assert isinstance(found.error, GitHubError)
        assert found.error.status == 403
        assert not found.in_place


class TestApply:
    def test_the_fixes_are_sent_in_order(self) -> None:
        transport = FakeGitHub(_answers(alerts=404, token="write"))
        github = GitHub("t", transport)
        found = review.review(github, REPO)
        applying.apply_fixes(github, found.fixes)
        assert [(r.method, r.path) for r in transport.sent] == [
            ("PUT", f"/repos/{REPO.slug}/vulnerability-alerts"),
            ("PUT", f"/repos/{REPO.slug}/actions/permissions/workflow"),
        ]

    def test_the_refs_a_fix_unprotects_are_named(self) -> None:
        check = model.SettingCheck(
            SettingKind.RELEASE_TAG_RULESET,
            SettingState.DRIFT,
            ("conditions",),
            unprotected=("refs/tags/x--v*",),
        )
        line = settingsreview.format_unprotected(check, dry_run=True).plain
        assert "would stop protecting refs/tags/x--v*" in line

    def test_a_dry_run_sends_nothing_and_fails_on_drift(self) -> None:
        transport = FakeGitHub(_answers(token="write"))
        github = GitHub("t", transport)
        found = review.review(github, REPO)
        assert not settingsreview.finish_settings(
            [found],
            [],
            dry_run=True,
            output=OutputFormat.HUMAN,
            file=None,
            github=github,
        )
        assert transport.sent == []

    def test_nothing_is_applied_when_a_repository_cannot_be_read(self) -> None:
        transport = FakeGitHub(_answers(token="write"))
        github = GitHub("t", transport)
        found = review.review(github, REPO)
        unread = review.RepositorySettings(
            Repository("iglootools", "x"),
            error=GitHubError(GitHubErrorKind.REQUEST_FAILED, "403", 403),
        )
        assert not settingsreview.finish_settings(
            [found, unread],
            [],
            dry_run=False,
            output=OutputFormat.HUMAN,
            file=None,
            github=github,
        )
        assert transport.sent == []

    def test_an_applied_run_with_everything_set_succeeds(self) -> None:
        transport = FakeGitHub(_answers(token="write"))
        github = GitHub("t", transport)
        found = review.review(github, REPO)
        assert settingsreview.finish_settings(
            [found],
            [],
            dry_run=False,
            output=OutputFormat.HUMAN,
            file=None,
            github=github,
        )
        assert len(transport.sent) == 1

    def test_an_audit_sends_nothing_and_fails_on_drift(self) -> None:
        transport = FakeGitHub(_answers(token="write"))
        github = GitHub("t", transport)
        found = review.review(github, REPO)
        assert not settingsreview.finish_settings(
            [found],
            [],
            dry_run=False,
            audit=True,
            output=OutputFormat.HUMAN,
            file=None,
            github=github,
        )
        assert transport.sent == []

    def test_the_json_names_the_gh_command_of_each_fix(self, tmp_path: Path) -> None:
        transport = FakeGitHub(_answers(alerts=404))
        github = GitHub("t", transport)
        found = review.review(github, REPO)
        out = tmp_path / "settings.json"
        settingsreview.finish_settings(
            [found],
            [],
            dry_run=True,
            output=OutputFormat.JSON,
            file=out,
            github=github,
        )
        fixes = [
            fix
            for setting in json.loads(out.read_text())["repositories"][0]["settings"]
            for fix in setting["fix"]
        ]
        assert [fix["gh"] for fix in fixes] == [
            (
                "gh api --method PUT -H 'X-GitHub-Api-Version: 2022-11-28'"
                f" repos/{REPO.slug}/vulnerability-alerts"
            ),
        ]

    def test_the_json_is_alone_on_stdout_when_fixes_are_applied(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        github = GitHub("t", FakeGitHub(_answers(token="write")))
        found = review.review(github, REPO)
        settingsreview.finish_settings(
            [found],
            [],
            dry_run=False,
            output=OutputFormat.JSON,
            file=None,
            github=github,
        )
        printed = capsys.readouterr()
        assert json.loads(printed.out)["dry_run"] is False
        assert "nbkp: set" in printed.err


class TestGhCommand:
    def test_a_request_without_a_body_is_one_line(self) -> None:
        command = applying.gh_command(Request("PUT", "/repos/o/r/vulnerability-alerts"))
        assert shlex.split(command) == [
            "gh",
            "api",
            "--method",
            "PUT",
            "-H",
            "X-GitHub-Api-Version: 2022-11-28",
            "repos/o/r/vulnerability-alerts",
        ]

    def test_a_body_goes_on_standard_input_as_it_is(self) -> None:
        body: Json = {"name": "it's main", "rules": [{"type": "deletion"}]}
        command = applying.gh_command(Request("POST", "/repos/o/r/rulesets", body))
        first, *lines, end = command.splitlines()
        assert first.endswith(" repos/o/r/rulesets --input - <<'JSON'")
        assert end == "JSON"
        assert json.loads("\n".join(lines)) == body


class TestCheckOrganization:
    def _checks(self, answer: Json) -> list[organization.OrganizationCheck]:
        transport = FakeGitHub({"/orgs/iglootools/installations": answer})
        return organization.check_organization(GitHub("t", transport), "iglootools")

    def test_both_apps_on_every_repository_pass(self) -> None:
        installations = [
            {"app_slug": app, "repository_selection": "all"}
            for app in (organization.RENOVATE_APP, organization.LOCK_APP)
        ]
        checks = self._checks({"installations": installations})
        assert all(check.passed for check in checks)

    def test_an_app_on_selected_repositories_or_missing_fails(self) -> None:
        installations = [
            {"app_slug": organization.RENOVATE_APP, "repository_selection": "selected"},
        ]
        wrong = {
            c.kind: c.wrong for c in self._checks({"installations": installations})
        }
        assert wrong == {
            OrganizationCheckKind.RENOVATE_APP: ("selected",),
            OrganizationCheckKind.RENOVATE_LOCK_APP: ("missing",),
        }

    def test_a_refused_read_fails_both_with_why(self) -> None:
        checks = self._checks(403)
        assert [check.passed for check in checks] == [False, False]
        assert [check.error and check.error.status for check in checks] == [403, 403]


class TestParseGitHubSettings:
    PATH = Path("pyproject.toml")

    def test_the_prefixes_are_read(self) -> None:
        assert parse_github_settings(PYPROJECT, self.PATH) == GitHubSettings(
            ("v", "nbkp--v"),
            ("nbkp-demo",),
        )

    def test_no_table_defaults_to_v(self) -> None:
        assert parse_github_settings("", self.PATH) == GitHubSettings(("v",))

    @pytest.mark.parametrize("value", ['"v"', '[""]', "[1]"])
    def test_a_malformed_value_is_an_error(self, value: str) -> None:
        text = f"[tool.iglootools.github]\nrelease-tag-prefixes = {value}\n"
        with pytest.raises(ProjectError):
            parse_github_settings(text, self.PATH)

    @pytest.mark.parametrize(
        "image",
        ["", "ghcr.io/iglootools/nbkp-demo", "nbkp-demo:latest", "Nbkp"],
    )
    def test_an_image_is_named_without_registry_owner_or_tag(self, image: str) -> None:
        text = f'[tool.iglootools.github]\npublic-images = ["{image}"]\n'
        with pytest.raises(ProjectError):
            parse_github_settings(text, self.PATH)


class TestPublicImages:
    def test_a_private_image_is_left_to_be_made_public_by_hand(self) -> None:
        found = _review(_answers(demo_image=403))
        check = _check(found, SettingKind.PUBLIC_IMAGES)
        assert check.state is SettingState.DRIFT
        assert check.differences == ("nbkp-demo",)
        assert check.fix == ()
        assert check.pages == (
            "https://github.com/organizations/iglootools/settings/packages",
            "https://github.com/orgs/iglootools/packages/container/nbkp-demo/settings",
        )
        assert not found.in_place

    def test_the_pages_to_set_it_on_are_printed(self) -> None:
        check = _check(_review(_answers(demo_image=403)), SettingKind.PUBLIC_IMAGES)
        line = settingsreview.format_setting(check, dry_run=True).plain
        assert all(page in line for page in check.pages)

    def test_a_repository_that_lists_no_image_does_not_use_it(self) -> None:
        found = _review(_answers(pyproject=None, demo_image=403))
        assert _check(found, SettingKind.PUBLIC_IMAGES).state is SettingState.NOT_USED

    def test_a_registry_that_fails_leaves_the_repository_unread(self) -> None:
        found = _review(_answers(demo_image=500))
        assert isinstance(found.error, GitHubError)
        assert found.error.status == 500


class TestSecretScanning:
    def test_scanning_turned_off_is_turned_on_with_push_protection(self) -> None:
        found = _review(_answers(scanning="disabled"))
        check = _check(found, SettingKind.SECRET_SCANNING)
        assert check.state is model.SettingState.DRIFT
        assert check.differences == features.SECRET_SCANNING
        assert check.fix == (
            Request(
                "PATCH",
                f"/repos/{REPO.slug}",
                {
                    "security_and_analysis": {
                        "secret_scanning": {"status": "enabled"},
                        "secret_scanning_push_protection": {"status": "enabled"},
                    },
                },
            ),
        )

    def test_a_repository_github_offers_no_scanning_is_unavailable(self) -> None:
        check = _check(_review(_answers(scanning=None)), SettingKind.SECRET_SCANNING)
        assert check.state is model.SettingState.UNAVAILABLE
