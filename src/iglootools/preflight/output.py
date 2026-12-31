"""
The wording of a requirement check, for the CLI modules to print.

Only CLI code imports this module: the check returns a status and its fields, and this
turns them into the text a user reads.
"""

from iglootools.preflight.requirements import Result, Status
from iglootools.services.github.client import TOKEN_VARIABLES


def format_status(result: Result) -> str:
    """Return where a requirement was found, or why it is missing, in a few words."""
    match result.status:
        case Status.FOUND:
            return result.path
        case Status.NOT_ON_PATH:
            return "not on PATH"
        case Status.MISE_NOT_ON_PATH:
            return "mise is not on PATH"
        case Status.COMMAND_FAILED:
            return result.output
        case Status.TOOLS_INSTALLED:
            return "all installed"
        case Status.TOOLS_MISSING:
            return f"missing {', '.join(result.items)}"
        case Status.DEPENDENCIES_UP_TO_DATE:
            return "up to date"
        case Status.DEPENDENCIES_STALE:
            return f"stale: {'; '.join(result.items)}"
        case Status.TOKEN_FROM_VARIABLE:
            return f"from {result.variable}"
        case Status.TOKEN_FROM_GH:
            return "from gh"
        case Status.NO_TOKEN_NOR_GH:
            return f"no {' or '.join(TOKEN_VARIABLES)}, and no gh"
        case Status.GH_NOT_LOGGED_IN:
            return "gh is not logged in"
