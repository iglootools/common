from pathlib import Path

from iglootools.standards.githubworkflows import lint
from tests.conftest import track


def test_workflow_files_lists_only_tracked_top_level_workflows(git_repo: Path) -> None:
    track(git_repo, ".github/workflows/preflight.yml", "name: preflight\n")
    track(git_repo, ".github/workflows/release.yaml", "name: release\n")
    track(git_repo, ".github/workflows/README.md", "# Workflows\n")
    track(git_repo, ".github/workflows/scripts/helper.yml", "x: 1\n")
    track(git_repo, ".github/dependabot.yml", "version: 2\n")
    (git_repo / ".github/workflows/draft.yml").write_text("x: 1\n", encoding="utf-8")
    assert lint.workflow_files(git_repo) == [
        Path(".github/workflows/preflight.yml"),
        Path(".github/workflows/release.yaml"),
    ]


def test_arbitre_files_adds_dependabot_actions_and_the_lock(git_repo: Path) -> None:
    track(git_repo, ".github/workflows/preflight.yml", "name: preflight\n")
    track(git_repo, ".github/workflows/actions.lock", "{}\n")
    track(git_repo, ".github/dependabot.yml", "version: 2\n")
    track(git_repo, ".github/actions/setup/action.yml", "name: setup\n")
    track(git_repo, "action.yaml", "name: root\n")
    track(git_repo, ".github/labeler.yml", "x: 1\n")
    assert lint.arbitre_files(git_repo) == [
        Path(".github/actions/setup/action.yml"),
        Path(".github/dependabot.yml"),
        Path(".github/workflows/actions.lock"),
        Path(".github/workflows/preflight.yml"),
        Path("action.yaml"),
    ]


def test_workflow_files_is_empty_without_workflows(git_repo: Path) -> None:
    assert lint.workflow_files(git_repo) == []


def test_arbitre_runs_the_given_shellcheck_and_config_and_no_pyflakes() -> None:
    assert lint.arbitre_command(
        [Path(".github/workflows/preflight.yml")],
        "/bin/shellcheck",
        Path("/scratch/arbitre.yaml"),
    ) == [
        "arbitre",
        "--shellcheck=/bin/shellcheck",
        "--pyflakes=",
        "--config-file=/scratch/arbitre.yaml",
        ".github/workflows/preflight.yml",
    ]


def test_composed_config_extends_the_project_config_after_the_shared_one() -> None:
    composed = lint.compose_config(Path("/pkg/shared.yaml"), Path("/repo/project.yaml"))
    assert composed == 'extends:\n  - "/pkg/shared.yaml"\n  - "/repo/project.yaml"\n'


def test_composed_config_extends_only_the_shared_one_without_a_project_config() -> None:
    assert lint.compose_config(Path("/pkg/shared.yaml"), None) == (
        'extends:\n  - "/pkg/shared.yaml"\n'
    )


def test_shared_config_ships_with_the_package() -> None:
    assert lint.SHARED_CONFIG.is_file()


def test_project_lists_its_workflows_in_continuous_integration(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/continuous-integration.md").write_text("", encoding="utf-8")
    (tmp_path / "CONTRIBUTING.md").write_text("", encoding="utf-8")
    assert lint.listing_document(tmp_path) == Path("docs/continuous-integration.md")


def test_project_without_docs_lists_its_workflows_in_contributing(
    tmp_path: Path,
) -> None:
    (tmp_path / "CONTRIBUTING.md").write_text("", encoding="utf-8")
    assert lint.listing_document(tmp_path) == Path("CONTRIBUTING.md")
