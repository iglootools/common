from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.foundation.versions import CommitSha, parse_version
from iglootools.standards.githubworkflows import callers, rendering, workflowfacts
from iglootools.standards.githubworkflows.workflowrules.check import check_workflow
from iglootools.standards.githubworkflows.workflowrules.listing import check_listing
from iglootools.standards.githubworkflows.workflowrules.model import (
    WorkflowFinding,
    WorkflowRule,
)
from iglootools.standards.githubworkflows.workflowrules.shared import (
    check_dependency_submission,
    check_shared_workflows,
)
from iglootools.standards.githubworkflows.workflowrules.toolsetup import (
    SHARED_MISE_WORKFLOWS,
)

MARKER = "# renovate: datasource=github-releases depName=jdx/mise"
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7"
MISE = "jdx/mise-action@7a4e45a543138629540c9a1616d08632b893e492 # v5"


def _load(
    tmp_path: Path,
    text: str,
    name: str = "preflight.yml",
) -> workflowfacts.Workflow:
    """Write one workflow and read its facts with the real arbitre."""
    path = Path(".github/workflows", name)
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / path).write_text(dedent(text), encoding="utf-8")
    [workflow] = workflowfacts.load_workflows(tmp_path, [path])
    return workflow


def _rules(
    tmp_path: Path,
    text: str,
    name: str = "preflight.yml",
) -> list[WorkflowRule]:
    return [f.rule for f in check_workflow(_load(tmp_path, text, name))]


def _drop(text: str, *fragments: str) -> str:
    """Remove every line of *text* holding one of *fragments*."""
    return "".join(
        line
        for line in text.splitlines(keepends=True)
        if not any(fragment in line for fragment in fragments)
    )


RUN_PREFLIGHT = "uv run --no-sync iglootools repo checks preflight"
RUN_BUILD = "uv run --no-sync iglootools repo python build"
RUN_RELEASE = "pnpm exec semantic-release"


def _compliant(*, job: str = "preflight", command: str = RUN_PREFLIGHT) -> str:
    return f"""\
        name: preflight

        # Runs every lint and test on each pull request.

        on:
          # gh workflow run preflight.yml --ref <branch>
          workflow_dispatch:
          repository_dispatch:
          pull_request:

        concurrency:
          group: ${{{{ github.workflow }}}}-${{{{ github.ref }}}}
          cancel-in-progress: true

        jobs:
          {job}:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            permissions:
              contents: read
            steps:
              - uses: {CHECKOUT}
              - uses: {MISE}
                with:
                  {MARKER}
                  version: 2026.11.12
              - run: {command}
        """


class TestCheckWorkflow:
    def test_compliant_workflow_has_no_findings(self, tmp_path: Path) -> None:
        assert _rules(tmp_path, _compliant()) == []

    def test_name_other_than_the_file_stem_is_reported(self, tmp_path: Path) -> None:
        text = _compliant().replace("name: preflight", "name: checks", 1)
        [finding] = check_workflow(_load(tmp_path, text))
        assert finding == WorkflowFinding(
            Path(".github/workflows/preflight.yml"),
            1,
            WorkflowRule.WORKFLOW_NAME,
            subject="checks",
            expected="preflight",
        )

    def test_missing_description_is_reported(self, tmp_path: Path) -> None:
        text = _drop(_compliant(), "# Runs every lint")
        assert _rules(tmp_path, text) == [WorkflowRule.WORKFLOW_DESCRIPTION]

    def test_each_missing_dispatch_trigger_is_reported(self, tmp_path: Path) -> None:
        text = _drop(_compliant(), "_dispatch:", "gh workflow run")
        assert [(f.rule, f.subject) for f in check_workflow(_load(tmp_path, text))] == [
            (WorkflowRule.MANUAL_DISPATCH, "workflow_dispatch"),
            (WorkflowRule.MANUAL_DISPATCH, "repository_dispatch"),
        ]

    def test_dispatch_without_a_usage_comment_is_reported(self, tmp_path: Path) -> None:
        text = _drop(_compliant(), "gh workflow run")
        assert _rules(tmp_path, text) == [WorkflowRule.DISPATCH_HINT]

    def test_reusable_workflow_needs_no_dispatch(self, tmp_path: Path) -> None:
        text = """\
            name: reusable-check

            # Checks a caller's repository.

            on:
              workflow_call:

            jobs:
              check:
                runs-on: ubuntu-latest
                timeout-minutes: 10
                permissions:
                  contents: read
                steps:
                  - run: echo checked
            """
        assert _rules(tmp_path, text, "reusable-check.yml") == []

    def test_lock_regenerator_caller_needs_no_dispatch(self, tmp_path: Path) -> None:
        text = """\
            name: renovate-mise-lock

            # Regenerates mise.lock on Renovate's branches.

            on:
              push:
                branches: ["renovate/**"]

            concurrency:
              group: renovate-mise-lock-${{ github.ref }}
              cancel-in-progress: true

            jobs:
              mise-lock:
                permissions:
                  contents: write # pushes the regenerated lock
                uses: ./.github/workflows/reusable-renovate-mise-lock.yml
                with:
                  # renovate: datasource=github-releases depName=jdx/mise
                  version: 2026.11.12
            """
        assert _rules(tmp_path, text, "renovate-mise-lock.yml") == []

    def test_job_not_named_after_its_command_is_reported(self, tmp_path: Path) -> None:
        [finding] = check_workflow(_load(tmp_path, _compliant(job="checks")))
        assert (finding.rule, finding.subject, finding.expected) == (
            WorkflowRule.JOB_NAME,
            "checks",
            "preflight",
        )

    def test_job_ending_in_an_action_is_named_after_what_it_delivers(
        self,
        tmp_path: Path,
    ) -> None:
        text = _compliant(job="publish", command=RUN_BUILD).replace(
            f"      - run: {RUN_BUILD}\n",
            f"      - run: {RUN_BUILD}\n              - uses: {CHECKOUT}\n",
        )
        assert _rules(tmp_path, text) == []

    @pytest.mark.parametrize(
        ("command", "job"),
        [
            (RUN_PREFLIGHT, "preflight"),
            (f"{RUN_PREFLIGHT} --quick", "preflight-quick"),
            ("iglootools repo checks preflight --quick", "preflight-quick"),
            (RUN_BUILD, "build"),
            ("iglootools repo checks test integration-fs", "test-integration-fs"),
            ("iglootools repo checks test --test-runtime wsl2", "test-wsl2"),
            ('iglootools repo checks test "$SUITE" --test-runtime "$RUNTIME"', "test"),
            ("iglootools repo checks lint", "lint"),
        ],
    )
    def test_a_job_s_name_follows_from_its_command(
        self,
        tmp_path: Path,
        command: str,
        job: str,
    ) -> None:
        assert _rules(tmp_path, _compliant(job=job, command=command)) == []
        [finding] = check_workflow(
            _load(tmp_path, _compliant(job="checks", command=command)),
        )
        assert finding.expected == job

    def test_a_job_running_several_commands_has_a_name_of_its_own(
        self,
        tmp_path: Path,
    ) -> None:
        text = _compliant(job="checks").replace(
            f"- run: {RUN_PREFLIGHT}",
            f"- run: {RUN_BUILD}\n              - run: {RUN_PREFLIGHT}",
        )
        assert _rules(tmp_path, text) == []

    def test_a_command_named_in_a_comment_is_not_run(self, tmp_path: Path) -> None:
        text = _compliant().replace(
            f"- run: {RUN_PREFLIGHT}",
            f"- run: |\n                  # was {RUN_BUILD}\n"
            f"                  {RUN_PREFLIGHT}",
        )
        assert _rules(tmp_path, text) == []

    def test_mise_version_without_the_marker_is_reported(self, tmp_path: Path) -> None:
        text = _drop(_compliant(), MARKER)
        [finding] = check_workflow(_load(tmp_path, text))
        assert (finding.rule, finding.subject) == (
            WorkflowRule.MISE_VERSION_PIN,
            "2026.11.12",
        )

    def test_mise_step_without_a_version_is_reported(self, tmp_path: Path) -> None:
        text = _drop(_compliant(), "with:", MARKER, "version:")
        assert _rules(tmp_path, text) == [WorkflowRule.MISE_VERSION_PIN]

    def test_version_passed_on_from_an_input_is_not_checked(
        self,
        tmp_path: Path,
    ) -> None:
        text = _compliant().replace(
            f"{MARKER}\n                  version: 2026.11.12",
            "version: ${{ github.event.inputs.version }}",
        )
        assert _rules(tmp_path, text) == []

    def test_install_false_without_env_false_is_reported(self, tmp_path: Path) -> None:
        text = _compliant().replace(
            "version: 2026.11.12",
            "version: 2026.11.12\n                  install: false",
        )
        assert _rules(tmp_path, text) == [WorkflowRule.MISE_INSTALL_ENV]

    def test_install_false_with_env_false_passes(self, tmp_path: Path) -> None:
        text = _compliant().replace(
            "version: 2026.11.12",
            "version: 2026.11.12\n                  install: false\n"
            "                  env: false",
        )
        assert _rules(tmp_path, text) == []


class TestConcurrency:
    def test_a_cancelling_group_on_a_push_to_main_needs_a_group_per_commit(
        self,
        tmp_path: Path,
    ) -> None:
        text = _compliant().replace(
            "  pull_request:\n",
            "  pull_request:\n          push:\n            branches: [main]\n",
        )
        assert WorkflowRule.CONCURRENCY_MAIN in _rules(tmp_path, text)

    def test_a_group_keyed_by_the_sha_on_main_passes(self, tmp_path: Path) -> None:
        text = (
            _compliant()
            .replace(
                "  pull_request:\n",
                "  pull_request:\n          push:\n            branches: [main]\n",
            )
            .replace(
                "-${{ github.ref }}",
                "-${{ github.ref == 'refs/heads/main' && github.sha || github.ref }}",
            )
        )
        assert WorkflowRule.CONCURRENCY_MAIN not in _rules(tmp_path, text)

    def test_a_tag_push_cancels_freely(self, tmp_path: Path) -> None:
        text = _compliant().replace(
            "  pull_request:\n",
            "  pull_request:\n          push:\n            tags: ['v*']\n",
        )
        assert WorkflowRule.CONCURRENCY_MAIN not in _rules(tmp_path, text)

    def test_a_reusable_workflow_leaves_concurrency_to_its_caller(
        self,
        tmp_path: Path,
    ) -> None:
        text = """\
            name: reusable-x

            # Does x for its caller.

            on:
              workflow_call:

            concurrency:
              group: x
              cancel-in-progress: false

            jobs:
              x:
                runs-on: ubuntu-latest
                timeout-minutes: 10
                permissions:
                  contents: read
                steps:
                  - run: echo x
            """
        assert WorkflowRule.REUSABLE_CONCURRENCY in _rules(
            tmp_path,
            text,
            "reusable-x.yml",
        )


SHARED_LINK_CHECKER = (
    "iglootools/common/.github/workflows/reusable-check-links.yml"
    "@3d3c42e5aac5ba805825da76410c181273ba90b1 # v4.5.0"
)


def _caller(inputs: str) -> str:
    return f"""\
        name: check-links

        # Checks the links every week.

        on:
          # gh workflow run check-links.yml --ref <branch>
          workflow_dispatch:
          repository_dispatch:

        concurrency:
          group: ${{{{ github.workflow }}}}
          cancel-in-progress: false

        jobs:
          check:
            permissions:
              contents: read
              issues: write
            uses: {SHARED_LINK_CHECKER}
            with:
              {inputs}
        """


class TestVersionInput:
    def test_a_caller_of_a_shared_mise_workflow_passes_version(
        self,
        tmp_path: Path,
    ) -> None:
        text = _caller(f"{MARKER}\n              version: 2026.11.12")
        assert WorkflowRule.VERSION_INPUT not in _rules(
            tmp_path,
            text,
            "check-links.yml",
        )

    def test_a_caller_without_version_is_reported(self, tmp_path: Path) -> None:
        text = _caller("paths: docs")
        assert WorkflowRule.VERSION_INPUT in _rules(tmp_path, text, "check-links.yml")

    def test_a_reusable_workflow_hands_on_its_version_input(
        self,
        tmp_path: Path,
    ) -> None:
        text = f"""\
            name: reusable-x

            # Does x for its caller.

            on:
              workflow_call:
                inputs:
                  version:
                    type: string
                    required: true

            jobs:
              x:
                runs-on: ubuntu-latest
                timeout-minutes: 10
                permissions:
                  contents: read
                steps:
                  - uses: {MISE}
                    with:
                      {MARKER}
                      version: 2026.11.12
            """
        assert WorkflowRule.VERSION_INPUT in _rules(tmp_path, text, "reusable-x.yml")

    def test_the_shared_list_names_the_shared_workflows_that_set_mise_up(
        self,
    ) -> None:
        workflows = Path(__file__).parents[3] / ".github" / "workflows"
        setting_up = {
            path.name
            for path in workflows.glob("reusable-*.yml")
            if "jdx/mise-action" in path.read_text(encoding="utf-8")
        }
        assert setting_up == SHARED_MISE_WORKFLOWS


class TestUvLocked:
    def test_a_command_that_syncs_without_uv_locked_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        workflow = _load(tmp_path, _compliant())
        rules = [f.rule for f in check_workflow(workflow, uses_uv=True)]
        assert WorkflowRule.UV_LOCKED in rules

    def test_uv_locked_in_the_env_passes(self, tmp_path: Path) -> None:
        text = _compliant().replace(
            "        jobs:\n",
            "        env:\n          UV_LOCKED: 1\n\n        jobs:\n",
        )
        workflow = _load(tmp_path, text)
        rules = [f.rule for f in check_workflow(workflow, uses_uv=True)]
        assert WorkflowRule.UV_LOCKED not in rules

    def test_a_project_without_uv_lock_is_not_checked(self, tmp_path: Path) -> None:
        assert WorkflowRule.UV_LOCKED not in _rules(tmp_path, _compliant())


class TestIgnoreComments:
    def test_trailing_comment_silences_its_line(self, tmp_path: Path) -> None:
        text = _compliant(job="checks").replace(
            "  checks:",
            "  checks: # iglootools: ignore=job-name the name a ruleset requires",
        )
        assert _rules(tmp_path, text) == []

    def test_comment_alone_silences_the_line_under_it(self, tmp_path: Path) -> None:
        text = _compliant(job="checks").replace(
            "  checks:",
            "  # iglootools: ignore=job-name the name a ruleset requires\n"
            "          checks:",
        )
        assert _rules(tmp_path, text) == []

    def test_comment_silences_only_the_rule_it_names(self, tmp_path: Path) -> None:
        text = _compliant(job="checks").replace(
            "  checks:",
            "  checks: # iglootools: ignore=workflow-name not this one",
        )
        assert _rules(tmp_path, text) == [WorkflowRule.JOB_NAME]

    def test_comment_without_a_reason_is_reported_and_silences_nothing(
        self,
        tmp_path: Path,
    ) -> None:
        text = _compliant(job="checks").replace(
            "  checks:",
            "  checks: # iglootools: ignore=job-name",
        )
        assert _rules(tmp_path, text) == [
            WorkflowRule.JOB_NAME,
            WorkflowRule.INVALID_IGNORE,
        ]

    def test_comment_naming_an_unknown_rule_is_reported(self, tmp_path: Path) -> None:
        text = _compliant().replace(
            "name: preflight",
            "name: preflight # iglootools: ignore=no-such-rule why",
            1,
        )
        [finding] = check_workflow(_load(tmp_path, text))
        assert (finding.rule, finding.subject) == (
            WorkflowRule.INVALID_IGNORE,
            "no-such-rule",
        )


DOC = Path("docs/continuous-integration.md")
PREFLIGHT = Path(".github/workflows/preflight.yml")
RELEASE = Path(".github/workflows/release.yml")


def _doc(rows: str) -> str:
    return dedent(f"""\
        # Continuous Integration

        ## Workflows

        | Workflow | Runs on | What it runs |
        |---|---|---|
        {rows}

        ## GitHub Config

        | `elsewhere.yml` | not in the section | ignored |
        """)


class TestCheckListing:
    def test_every_workflow_listed_passes(self) -> None:
        doc = _doc(
            "| `preflight.yml` | pull requests | preflight |\n"
            "        | `release.yml` | a dispatch | the release |",
        )
        assert check_listing([PREFLIGHT, RELEASE], DOC, doc) == []

    def test_several_workflows_in_one_row_are_listed(self) -> None:
        doc = _doc("| `preflight.yml`, `release.yml` | both | both |")
        assert check_listing([PREFLIGHT, RELEASE], DOC, doc) == []

    def test_unlisted_workflow_is_reported(self) -> None:
        doc = _doc("| `preflight.yml` | pull requests | preflight |")
        assert check_listing([PREFLIGHT, RELEASE], DOC, doc) == [
            WorkflowFinding(
                RELEASE,
                1,
                WorkflowRule.WORKFLOW_UNLISTED,
                "release.yml",
                str(DOC),
            ),
        ]

    def test_listed_workflow_that_does_not_exist_is_reported(self) -> None:
        doc = _doc(
            "| `preflight.yml` | pull requests | preflight |\n"
            "        | `gone.yml` | never | nothing |",
        )
        assert check_listing([PREFLIGHT], DOC, doc) == [
            WorkflowFinding(DOC, 8, WorkflowRule.LISTED_WORKFLOW_MISSING, "gone.yml"),
        ]

    def test_file_named_outside_the_first_cell_is_not_listed(self) -> None:
        doc = _doc("| the preflight | pull requests | `preflight.yml` |")
        assert [f.rule for f in check_listing([PREFLIGHT], DOC, doc)] == [
            WorkflowRule.WORKFLOW_UNLISTED,
        ]

    def test_section_at_a_deeper_level_ends_at_the_next_heading_above_it(
        self,
    ) -> None:
        doc = dedent("""\
            # Contributing

            ## Continuous Integration

            ### Workflows

            | `preflight.yml` | pull requests | preflight |

            ## Guidelines

            | `elsewhere.yml` | not in the section | ignored |
            """)
        assert check_listing([PREFLIGHT], Path("CONTRIBUTING.md"), doc) == []

    def test_document_without_the_section_is_reported(self) -> None:
        assert check_listing([PREFLIGHT], DOC, "# Building and Testing\n") == [
            WorkflowFinding(
                DOC,
                1,
                WorkflowRule.CI_SECTION_MISSING,
                "Workflows",
            ),
        ]

    def test_missing_document_is_reported(self) -> None:
        assert [f.rule for f in check_listing([PREFLIGHT], DOC, None)] == [
            WorkflowRule.CI_SECTION_MISSING,
        ]


PYPI = "pypa/gh-action-pypi-publish@ed0c53931b1dc9bd32cbe73a98c7f6766f8a527e # v1.13.0"


def _publish(*, permissions: str = "id-token: write", checkout: str = "") -> str:
    return f"""\
        name: publish

        # Publishes the release to PyPI.

        on:
          # gh workflow run publish.yml --ref <tag>
          workflow_dispatch:
          repository_dispatch:

        concurrency:
          group: ${{{{ github.workflow }}}}
          cancel-in-progress: false

        jobs:
          publish:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            permissions:
              {permissions} # trusted publishing
              contents: read # checkout
            steps:
              - uses: {CHECKOUT}
                with:
                  {checkout or "fetch-depth: 0"}
                  fetch-tags: true
              - uses: {PYPI}
        """


def _queued(text: str) -> str:
    return text.replace(
        "group: ${{ github.workflow }}-${{ github.ref }}\n"
        "          cancel-in-progress: true",
        "group: ${{ github.workflow }}\n          cancel-in-progress: false",
    )


def _rehearsable(text: str) -> str:
    """Give *text* a `dry-run` dispatch input, passed on to the release."""
    return text.replace(
        "workflow_dispatch:\n",
        "workflow_dispatch:\n"
        "            inputs:\n"
        "              dry-run:\n"
        "                type: boolean\n"
        "                default: false\n",
    ).replace(
        f"- run: {RUN_RELEASE}",
        f"- run: {RUN_RELEASE} ${{{{ inputs.dry-run == true && '--dry-run' || '' }}}}",
    )


SHARED_RELEASE = "iglootools/common/.github/workflows/reusable-release.yml"


def _release_caller(with_dry_run: str) -> str:
    return f"""\
        name: release

        # Tags the next version and creates the GitHub release.

        on:
          # gh workflow run release.yml -f dry-run=true
          workflow_dispatch:
            inputs:
              dry-run:
                type: boolean
                default: false
          repository_dispatch:

        concurrency:
          group: ${{{{ github.workflow }}}}
          cancel-in-progress: false

        jobs:
          release:
            permissions:
              contents: write
            uses: {SHARED_RELEASE}@{COMMON_SHA} # v4.5.0
        {with_dry_run}"""


class TestReleases:
    def test_a_release_that_cancels_is_reported(self, tmp_path: Path) -> None:
        text = _rehearsable(_compliant(job="release", command=RUN_RELEASE))
        assert _rules(tmp_path, text) == [WorkflowRule.RELEASE_QUEUE]

    def test_a_queued_release_passes(self, tmp_path: Path) -> None:
        text = _rehearsable(_queued(_compliant(job="release", command=RUN_RELEASE)))
        assert _rules(tmp_path, text) == []

    def test_a_release_without_a_dry_run_is_reported(self, tmp_path: Path) -> None:
        text = _queued(_compliant(job="release", command=RUN_RELEASE))
        assert _rules(tmp_path, text) == [WorkflowRule.RELEASE_DRY_RUN]

    def test_a_caller_passing_the_dry_run_on_passes(self, tmp_path: Path) -> None:
        text = _release_caller(
            "    with:\n              dry-run: ${{ inputs.dry-run == true }}\n",
        )
        assert _rules(tmp_path, text, "release.yml") == []

    def test_a_caller_dropping_the_dry_run_is_reported(self, tmp_path: Path) -> None:
        findings = check_workflow(_load(tmp_path, _release_caller(""), "release.yml"))
        assert [(f.rule, f.subject) for f in findings] == [
            (WorkflowRule.RELEASE_DRY_RUN, "declared"),
        ]

    def test_a_publish_needs_no_dry_run(self, tmp_path: Path) -> None:
        text = _queued(_compliant(job="deploy", command="pnpm publish"))
        assert _rules(tmp_path, text) == []

    def test_a_trusted_publish_passes(self, tmp_path: Path) -> None:
        assert _rules(tmp_path, _publish(), "publish.yml") == []

    def test_a_publish_without_the_oidc_token_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        text = _publish(permissions="actions: read")
        assert _rules(tmp_path, text, "publish.yml") == [
            WorkflowRule.TRUSTED_PUBLISHING,
        ]

    def test_a_publish_with_a_token_is_reported(self, tmp_path: Path) -> None:
        text = _publish().replace(
            f"- uses: {PYPI}",
            f"- uses: {PYPI}\n                with:\n"
            "                  password: ${{ secrets.PYPI_TOKEN }}",
        )
        assert WorkflowRule.TRUSTED_PUBLISHING in _rules(tmp_path, text, "publish.yml")

    def test_a_shallow_checkout_is_reported(self, tmp_path: Path) -> None:
        text = _publish(checkout="fetch-depth: 1")
        assert _rules(tmp_path, text, "publish.yml") == [
            WorkflowRule.RELEASE_CHECKOUT,
        ]


class TestSharedWorkflows:
    def test_the_plugin_tag_in_the_comment_is_reported(self, tmp_path: Path) -> None:
        text = _caller(f"{MARKER}\n              version: 2026.11.12").replace(
            "# v4.5.0",
            "# iglootools--v4.5.0",
        )
        assert _rules(tmp_path, text, "check-links.yml") == [
            WorkflowRule.SHARED_WORKFLOW_TAG,
        ]

    def test_a_uv_project_without_the_submission_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        workflows = [_load(tmp_path, _compliant())]
        findings = check_shared_workflows(workflows, uses_uv=True, locks_mise=False)
        assert [(f.rule, f.subject) for f in findings] == [
            (
                WorkflowRule.SHARED_WORKFLOW_USED,
                "reusable-uv-dependency-submission.yml",
            ),
        ]

    def test_a_copy_of_the_link_checker_is_reported(self, tmp_path: Path) -> None:
        text = _compliant().replace(f"- run: {RUN_PREFLIGHT}", "- run: lychee .")
        findings = check_shared_workflows(
            [_load(tmp_path, text)],
            uses_uv=False,
            locks_mise=False,
        )
        assert [f.rule for f in findings] == [WorkflowRule.SHARED_WORKFLOW_USED]


COMMON_SHA = CommitSha("536388d5808de49232756aad8322cfed6bb00d2c")


def _submission_caller() -> str:
    """Return the caller common generates, pinned to a real release."""
    template = next(
        t for t in callers.TEMPLATES if t.name == "uv-dependency-submission.yml"
    )
    return rendering.render(
        template,
        pin=rendering.Pin(parse_version("4.5.0"), COMMON_SHA),
        mise=None,
        apt_packages=None,
    )


class TestDependencySubmission:
    def _subjects(self, tmp_path: Path, text: str) -> list[str]:
        workflow = _load(tmp_path, text, "uv-dependency-submission.yml")
        return [f.subject for f in check_dependency_submission(workflow)]

    def test_the_guidelines_caller_passes_every_rule(self, tmp_path: Path) -> None:
        text = _submission_caller()
        assert _rules(tmp_path, text, "uv-dependency-submission.yml") == []

    def test_a_push_filtered_away_from_uv_lock_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        text = _submission_caller().replace('- "uv.lock"', '- "pyproject.toml"')
        assert self._subjects(tmp_path, text) == [
            "a push trigger on main that changes uv.lock",
        ]

    def test_a_push_to_any_uv_lock_passes(self, tmp_path: Path) -> None:
        text = _submission_caller().replace('- "uv.lock"', '- "**/uv.lock"')
        assert self._subjects(tmp_path, text) == []

    def test_no_schedule_is_reported(self, tmp_path: Path) -> None:
        text = _drop(_submission_caller(), "schedule:", "cron:")
        assert self._subjects(tmp_path, text) == ["a schedule, as a weekly floor"]

    def test_workflow_level_permissions_are_reported(self, tmp_path: Path) -> None:
        text = _submission_caller().replace(
            "permissions: {}",
            "permissions:\n  contents: read",
        )
        assert self._subjects(tmp_path, text) == [
            "`permissions: {}` at workflow level",
        ]

    def test_a_job_without_the_write_grant_is_reported(self, tmp_path: Path) -> None:
        text = _submission_caller().replace(
            "      contents: write",
            "      contents: read",
        )
        assert self._subjects(tmp_path, text) == ["`contents: write` on its job"]

    def test_another_job_sharing_the_workflow_is_reported(
        self,
        tmp_path: Path,
    ) -> None:
        text = (
            _submission_caller()
            + "  other:\n    runs-on: ubuntu-latest\n    timeout-minutes: 5\n"
            "    steps:\n      - run: echo hi\n"
        )
        assert self._subjects(tmp_path, text) == [
            "a workflow of its own: job 'other' shares it",
        ]

    def test_a_workflow_calling_something_else_is_left_alone(
        self,
        tmp_path: Path,
    ) -> None:
        workflow = _load(tmp_path, _compliant())
        assert check_dependency_submission(workflow) == []


class TestPathFilters:
    def _filtered(self, filters: str, *, command: str = RUN_PREFLIGHT) -> str:
        return _compliant(command=command).replace(
            "  pull_request:\n",
            f"  pull_request:\n{filters}",
        )

    def test_a_check_run_filtered_by_path_is_reported(self, tmp_path: Path) -> None:
        text = self._filtered("            paths-ignore:\n              - '**.md'\n")
        [finding] = check_workflow(_load(tmp_path, text))
        assert (finding.rule, finding.subject, finding.expected) == (
            WorkflowRule.PATH_FILTER,
            "pull_request",
            "paths-ignore",
        )

    def test_a_paths_filter_is_reported_too(self, tmp_path: Path) -> None:
        text = self._filtered("            paths:\n              - 'src/**'\n")
        assert _rules(tmp_path, text) == [WorkflowRule.PATH_FILTER]

    def test_a_workflow_that_runs_no_check_may_filter(self, tmp_path: Path) -> None:
        text = self._filtered(
            "            paths:\n              - 'docs/**'\n",
            command="iglootools repo demo record",
        ).replace("  preflight:\n", "  demo-record:\n")
        assert WorkflowRule.PATH_FILTER not in _rules(tmp_path, text)

    def test_an_ignore_comment_silences_it(self, tmp_path: Path) -> None:
        text = self._filtered(
            "            paths:\n              - 'src/**'\n",
        ).replace(
            "  pull_request:\n",
            "  pull_request: # iglootools: ignore=path-filter only src is checked\n",
        )
        assert _rules(tmp_path, text) == []
