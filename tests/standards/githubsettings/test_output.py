from pathlib import Path

from iglootools.projectfacts.errors import ProjectError, ProjectErrorKind
from iglootools.services.github.client import GitHubError, GitHubErrorKind
from iglootools.standards.githubsettings.output import format_read_error


def test_a_github_refusal_reads_as_githubs_message() -> None:
    error = GitHubError(GitHubErrorKind.REQUEST_FAILED, "GET /x: 403 Forbidden", 403)
    assert format_read_error(error) == "GET /x: 403 Forbidden"


def test_a_wrong_setting_names_it() -> None:
    error = ProjectError(
        ProjectErrorKind.INVALID_SETTING,
        Path("pyproject.toml"),
        "github",
    )
    assert format_read_error(error) == (
        "pyproject.toml: github in [tool.iglootools] has a wrong type or value"
    )
