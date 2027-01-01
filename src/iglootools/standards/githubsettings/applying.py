"""Send the requests that bring settings in line, or word them for `gh`."""

import json
import shlex
from collections.abc import Sequence

from iglootools.services.github.client import API_VERSION, GitHub
from iglootools.standards.githubsettings.model import Request, SettingCheck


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
