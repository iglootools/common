"""
The wording of the github group's results, for the CLI modules to print.

Only CLI code imports this module: the core returns kinds and fields, and these
functions turn them into the unindented text a user reads.
"""

import tomllib

from iglootools.projectfacts.errors import ProjectError, ProjectErrorKind
from iglootools.services.github.client import GitHubError
from iglootools.standards.githubsettings.review import ReadError


def format_read_error(error: ReadError) -> str:
    """Return why a repository's settings, or the organization's, could not be read."""
    match error:
        case GitHubError():
            return error.detail
        case ProjectError():
            return _format_project_error(error)
        case tomllib.TOMLDecodeError():
            return f"pyproject.toml is not valid TOML: {error}"


def _format_project_error(error: ProjectError) -> str:
    match error.kind:
        case ProjectErrorKind.NO_PYPROJECT:
            return f"{error.path} not found"
        case ProjectErrorKind.NO_PROJECT_NAME:
            return f"{error.path} has no [project] name"
        case ProjectErrorKind.INVALID_SETTING:
            return (
                f"{error.path}: {error.setting} in [tool.iglootools] has a wrong type"
                " or value"
            )
        case ProjectErrorKind.UNKNOWN_SETTING:
            return f"{error.path}: [tool.iglootools] has no setting {error.setting}"
