from pathlib import Path

import pytest
from typer.testing import CliRunner

from iglootools.cli import app
from iglootools.foundation.versions import CommitSha, parse_version
from iglootools.standards.githubworkflows import (
    callers,
    generate,
    misepin,
    rendering,
    workflowfacts,
)
from iglootools.standards.githubworkflows.callers import Facts
from iglootools.standards.githubworkflows.generate import Generated
from iglootools.standards.githubworkflows.rendering import (
    GenerateError,
    GenerateErrorKind,
    Pin,
)
from iglootools.standards.githubworkflows.workflowrules.check import check_workflow
from tests.conftest import track

SHA = CommitSha("536388d5808de49232756aad8322cfed6bb00d2c")
PIN = Pin(parse_version("4.8.0"), SHA)
MARKER = misepin.MISE_VERSION_MARKER
PREFLIGHT = f"name: preflight\n# {MARKER}\n      {MARKER}\n      version: 2026.12.2\n"

runner = CliRunner()


def _facts(
    *tracked: str,
    builds_package: bool = False,
    is_common: bool = False,
    apt_packages: tuple[str, ...] | None = None,
    hand_written: tuple[str, ...] = (),
    retried: tuple[str, ...] = (),
) -> Facts:
    return Facts(
        tracked=frozenset(tracked),
        builds_package=builds_package,
        is_common=is_common,
        demo_script="demo/demo.sh",
        demo_apt_packages=apt_packages,
        hand_written=hand_written,
        retried=retried,
    )


def _template(name: str) -> callers.Template:
    return next(t for t in callers.TEMPLATES if t.name == name)


def _names(facts: Facts) -> list[str]:
    return [template.name for template in callers.wanted(facts)]


class TestWanted:
    def test_a_python_cli_with_a_demo_gets_every_caller(self) -> None:
        facts = _facts("uv.lock", "mise.lock", "demo/demo.sh", builds_package=True)
        assert _names(facts) == [
            "check-links.yml",
            "renovate-mise-lock.yml",
            "uv-dependency-submission.yml",
            "release.yml",
            "demo.yml",
        ]

    def test_common_cuts_its_own_releases(self) -> None:
        facts = _facts("uv.lock", "mise.lock", builds_package=True, is_common=True)
        assert "release.yml" not in _names(facts)

    def test_a_project_without_a_package_gets_no_release(self) -> None:
        assert _names(_facts("uv.lock", "mise.lock")) == [
            "check-links.yml",
            "renovate-mise-lock.yml",
            "uv-dependency-submission.yml",
        ]

    def test_a_project_with_a_retry_policy_gets_the_retry_workflow(self) -> None:
        facts = _facts(retried=("check-links",))
        assert _names(facts) == ["check-links.yml", "retry-scheduled-workflows.yml"]

    def test_a_hand_written_workflow_is_left_out(self) -> None:
        facts = _facts("uv.lock", hand_written=("check-links.yml",))
        assert _names(facts) == ["uv-dependency-submission.yml"]


class TestRender:
    def test_it_starts_with_the_header_and_pins_the_release(self) -> None:
        text = rendering.render(
            _template("check-links.yml"),
            pin=PIN,
            mise="2026.12.2",
            apt_packages=None,
        )
        assert text.startswith(rendering.HEADER + "name: check-links\n")
        assert f"reusable-check-links.yml@{SHA} # v4.8.0\n" in text
        assert f"{MARKER}\n      version: 2026.12.2\n" in text
        assert "<" + "mise-version>" not in text

    def test_common_calls_its_own_copy_by_path(self) -> None:
        text = rendering.render(
            _template("release.yml"),
            pin=None,
            mise=None,
            apt_packages=None,
        )
        assert "uses: ./.github/workflows/reusable-release.yml\n" in text

    def test_no_apt_packages_leaves_the_line_and_its_comment_out(self) -> None:
        text = rendering.render(
            _template("demo.yml"),
            pin=PIN,
            mise="2026.12.2",
            apt_packages=None,
        )
        assert "apt-packages" not in text
        assert text.endswith(
            "tag: ${{ inputs.tag || github.event.client_payload.tag }}\n",
        )

    def test_apt_packages_are_written_as_one_string(self) -> None:
        def render(packages: tuple[str, ...]) -> str:
            return rendering.render(
                _template("demo.yml"),
                pin=PIN,
                mise="2026.12.2",
                apt_packages=packages,
            )

        assert 'apt-packages: ""\n' in render(())
        assert 'apt-packages: "pv tree"\n' in render(("pv", "tree"))

    def test_no_link_paths_leaves_the_shared_default(self) -> None:
        text = rendering.render(
            _template("check-links.yml"),
            pin=PIN,
            mise="2026.12.2",
            apt_packages=None,
        )
        assert "paths" not in text
        assert text.endswith("version: 2026.12.2\n")

    def test_link_paths_are_written_as_one_string(self) -> None:
        text = rendering.render(
            _template("check-links.yml"),
            pin=PIN,
            mise="2026.12.2",
            apt_packages=None,
            link_paths=("./docs/**/*.md", "./README.md"),
        )
        assert text.endswith('paths: "./docs/**/*.md ./README.md"\n')

    def test_a_missing_mise_version_is_an_error(self) -> None:
        with pytest.raises(GenerateError) as raised:
            rendering.render(
                _template("check-links.yml"),
                pin=PIN,
                mise=None,
                apt_packages=None,
            )
        assert raised.value.kind == GenerateErrorKind.NO_MISE_VERSION


class TestMiseVersion:
    def test_the_file_keeps_its_own_version(self) -> None:
        current = f"    {MARKER}\n    version: 2026.1.0\n"
        others = [f"{MARKER}\nversion: 2026.12.2\n"]
        assert misepin.mise_version(current, others) == "2026.1.0"

    def test_a_new_file_takes_the_newest_of_the_others(self) -> None:
        others = [
            f"{MARKER}\nversion: 2026.9.10\n",
            f"{MARKER}\nversion: 2026.12.2\n",
            "version: 2027.1.0\n",
        ]
        assert misepin.mise_version(None, others) == "2026.12.2"

    def test_none_without_a_marked_version(self) -> None:
        assert misepin.mise_version(None, ["version: 2027.1.0\n"]) is None


class TestPlan:
    def test_an_up_to_date_workflow_is_unchanged(self) -> None:
        facts = _facts("uv.lock", hand_written=("check-links.yml",))
        [first] = generate.plan(facts, pin=PIN, currents={}, others=[])
        assert isinstance(first, Generated)
        assert first.changed
        assert first.path == Path(".github/workflows/uv-dependency-submission.yml")
        [again] = generate.plan(
            facts,
            pin=PIN,
            currents={"uv-dependency-submission.yml": first.text},
            others=[],
        )
        assert isinstance(again, Generated)
        assert not again.changed

    def test_a_workflow_without_a_mise_version_is_refused(self) -> None:
        found = generate.plan(
            _facts("mise.lock", hand_written=("check-links.yml",)),
            pin=PIN,
            currents={},
            others=[],
        )
        assert [(e.kind, e.subject) for e in found if isinstance(e, GenerateError)] == [
            (GenerateErrorKind.NO_MISE_VERSION, "renovate-mise-lock.yml"),
        ]

    def test_apt_packages_the_settings_do_not_name_are_not_dropped(self) -> None:
        current = 'name: demo\n    with:\n      apt-packages: "pv"\n'
        found = generate.plan(
            _facts("demo/demo.sh", hand_written=("check-links.yml",)),
            pin=PIN,
            currents={"demo.yml": current},
            others=[PREFLIGHT],
        )
        assert [(e.kind, e.subject) for e in found if isinstance(e, GenerateError)] == [
            (GenerateErrorKind.UNSET_APT_PACKAGES, "demo.yml"),
        ]

    def test_an_unknown_hand_written_workflow_is_an_error(self) -> None:
        with pytest.raises(GenerateError) as raised:
            generate.plan(
                _facts(hand_written=("preflight.yml",)),
                pin=PIN,
                currents={},
                others=[],
            )
        assert (raised.value.kind, raised.value.subject) == (
            GenerateErrorKind.UNKNOWN_HAND_WRITTEN,
            "preflight.yml",
        )


@pytest.mark.parametrize("template", callers.TEMPLATES, ids=lambda t: t.name)
@pytest.mark.parametrize("pin", [PIN, None], ids=["pinned", "common"])
def test_every_template_passes_the_workflow_rules(
    tmp_path: Path,
    template: callers.Template,
    pin: Pin | None,
) -> None:
    path = rendering.WORKFLOWS_DIR / template.name
    (tmp_path / path).parent.mkdir(parents=True)
    text = rendering.render(
        template,
        pin=pin,
        mise="2026.12.2",
        apt_packages=("pv",),
        link_paths=("./docs/**/*.md",),
    )
    (tmp_path / path).write_text(text, encoding="utf-8")
    [workflow] = workflowfacts.load_workflows(tmp_path, [path])
    assert check_workflow(workflow) == []


class TestCheckRetried:
    def test_a_workflow_on_a_schedule_can_be_retried(self) -> None:
        text = 'on:\n  schedule:\n    - cron: "00 6 * * 2"\n'
        generate.check_retried(["test-macos"], {"test-macos.yml": text})

    @pytest.mark.parametrize(
        "texts",
        [{}, {"test-macos.yml": "# On a schedule: soon.\non:\n  push:\n"}],
        ids=["missing", "no-schedule"],
    )
    def test_any_other_is_an_error(self, texts: dict[str, str]) -> None:
        with pytest.raises(GenerateError) as raised:
            generate.check_retried(["test-macos"], texts)
        assert (raised.value.kind, raised.value.subject) == (
            GenerateErrorKind.UNSCHEDULED_RETRY,
            "test-macos.yml",
        )


def _lock(version: str = "4.8.0") -> str:
    url = f"https://github.com/iglootools/common?rev=v{version}#{SHA}"
    return f'source = {{ git = "{url}" }}\n'


def iglootools(repo: Path, *args: str) -> tuple[int, str]:
    result = runner.invoke(app, ["--root", str(repo), *args])
    return result.exit_code, result.output


class TestCommand:
    def test_it_writes_then_finds_nothing_to_do(self, git_repo: Path) -> None:
        track(git_repo, "uv.lock", _lock())
        track(git_repo, ".github/workflows/preflight.yml", PREFLIGHT)
        code, output = iglootools(git_repo, "repo", "github-workflows", "generate")
        assert code == 0
        assert "Wrote .github/workflows/check-links.yml." in output
        links = (git_repo / ".github/workflows/check-links.yml").read_text()
        assert f"@{SHA} # v4.8.0" in links
        assert "version: 2026.12.2" in links
        code, output = iglootools(
            git_repo,
            "repo",
            "github-workflows",
            "generate",
            "--check",
        )
        assert (code, output) == (0, "The 2 generated workflow(s) are up to date.\n")

    def test_a_generated_workflow_can_be_retried_before_it_is_written(
        self,
        git_repo: Path,
    ) -> None:
        track(git_repo, "uv.lock", _lock())
        track(git_repo, ".github/workflows/preflight.yml", PREFLIGHT)
        track(
            git_repo,
            "pyproject.toml",
            '[tool.iglootools.workflows.retry.check-links]\nwhen = "no-runner"\n',
        )
        code, output = iglootools(git_repo, "repo", "github-workflows", "generate")
        assert code == 0
        assert "Wrote .github/workflows/retry-scheduled-workflows.yml." in output

    def test_a_retry_policy_for_no_scheduled_workflow_fails(
        self,
        git_repo: Path,
    ) -> None:
        track(git_repo, "uv.lock", _lock())
        track(git_repo, ".github/workflows/preflight.yml", PREFLIGHT)
        track(
            git_repo,
            "pyproject.toml",
            '[tool.iglootools.workflows.retry.preflight]\nwhen = "no-runner"\n',
        )
        code, output = iglootools(
            git_repo,
            "repo",
            "github-workflows",
            "generate",
            "--check",
        )
        assert code == 1
        assert "workflows.retry.preflight" in output

    def test_check_names_what_is_stale_and_fails(self, git_repo: Path) -> None:
        track(git_repo, "uv.lock", _lock())
        track(git_repo, ".github/workflows/uv-dependency-submission.yml", "name: x\n")
        code, output = iglootools(
            git_repo,
            "repo",
            "github-workflows",
            "generate",
            "--check",
        )
        assert code == 1
        assert (
            ".github/workflows/uv-dependency-submission.yml is out of date." in output
        )
        assert "check-links" in output
        assert (
            git_repo / ".github/workflows/uv-dependency-submission.yml"
        ).read_text() == ("name: x\n")

    def test_without_the_command_locked_there_is_no_pin(self, git_repo: Path) -> None:
        track(git_repo, "uv.lock", "")
        code, output = iglootools(git_repo, "repo", "github-workflows", "generate")
        assert code == 1
        assert "uv.lock does not lock the iglootools command" in output
