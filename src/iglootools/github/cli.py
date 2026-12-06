"""
What the commands that work on GitHub share: the repository, the client, the settings.

The repository a command works on and an authenticated client, and what
`repo github-settings` and `workspace github-settings` share: printing the settings
each repository was found with, and applying the fixes.
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path

import typer
from rich.text import Text

from iglootools.cliwiring import (
    Mark,
    OutputFormat,
    emit,
    invocation,
    marked,
    say,
    warn,
)
from iglootools.github import settings
from iglootools.github.client import (
    GitHub,
    GitHubError,
    Repository,
    origin_repository,
    parse_slug,
    resolve_token,
)
from iglootools.github.output import format_read_error

REPO_OPTION = typer.Option(
    "--repo",
    help="owner/name of the repository; default: the origin remote.",
)

AUDIT_OPTION = typer.Option(
    "--audit",
    help=(
        "Print the gh commands that would apply the fixes, to read or run yourself;"
        " implies --dry-run."
    ),
)


def _repository(ctx: typer.Context, slug: str | None) -> Repository:
    if slug is not None:
        match parse_slug(slug):
            case None:
                warn(f"--repo takes owner/name, not {slug!r}.")
                raise typer.Exit(2)
            case repository:
                return repository
    try:
        return origin_repository(invocation(ctx).root)
    except GitHubError as error:
        warn(f"{error.detail}.")
        raise typer.Exit(2) from None


def github_session(ctx: typer.Context, slug: str | None) -> tuple[Repository, GitHub]:
    """
    Return the repository to work on and an authenticated client.

    Exits 2, saying why, when either cannot be had.
    """
    return _repository(ctx, slug), github_client(ctx)


def github_client(ctx: typer.Context) -> GitHub:
    """Return a GitHub client with the user's token; exit 2 when there is none."""
    try:
        return GitHub(resolve_token(invocation(ctx).root, environ=os.environ))
    except GitHubError as error:
        warn(f"No GitHub token: {error.detail}.")
        raise typer.Exit(2) from None


SETTINGS_GUIDELINE = (
    "https://github.com/iglootools/common/blob/main/guidelines/project-setup/"
    "repository.md#apply-the-shared-github-settings-with-iglootools"
)
"""Where each shared setting is explained, linked from the command's output."""

_SETTING_LABELS = {
    settings.SettingKind.MAIN_RULESET: "default branch ruleset",
    settings.SettingKind.RELEASE_TAG_RULESET: "release tag ruleset",
    settings.SettingKind.VULNERABILITY_ALERTS: "Dependabot alerts",
    settings.SettingKind.SECURITY_UPDATES: "Dependabot security updates",
    settings.SettingKind.PRIVATE_VULNERABILITY_REPORTING: (
        "private vulnerability reporting"
    ),
    settings.SettingKind.WORKFLOW_TOKEN: "read-only workflow token",
    settings.SettingKind.RENOVATE_LOCK_SECRETS: "Renovate lock secrets",
}

_UNAVAILABLE_REASONS = {
    settings.SettingKind.MAIN_RULESET: "a private repository on the free plan",
    settings.SettingKind.RELEASE_TAG_RULESET: "a private repository on the free plan",
    settings.SettingKind.PRIVATE_VULNERABILITY_REPORTING: "a private repository",
}

_ORGANIZATION_LABELS = {
    settings.OrganizationCheckKind.RENOVATE_APP: "Renovate app",
    settings.OrganizationCheckKind.LOCK_APP: f"{settings.LOCK_APP} app",
}


def format_setting(check: settings.SettingCheck, *, dry_run: bool) -> Text:
    """Return one setting's line, marked by how it compares with the shared one."""
    label = _SETTING_LABELS[check.kind]
    match check.state:
        case settings.SettingState.OK:
            return marked(Mark.OK, label, indent=1)
        case settings.SettingState.NOT_USED:
            return marked(Mark.SKIPPED, f"{label}: not used here", indent=1)
        case settings.SettingState.UNAVAILABLE:
            reason = _UNAVAILABLE_REASONS.get(check.kind, "this repository")
            return marked(Mark.SKIPPED, f"{label}: unavailable on {reason}", indent=1)
        case settings.SettingState.DRIFT if not check.fix:
            missing = ", ".join(check.differences)
            return marked(
                Mark.FAILED,
                f"{label}: missing {missing}; set by hand",
                indent=1,
            )
        case settings.SettingState.DRIFT:
            would = "[dry-run] Would set" if dry_run else "Setting"
            differs = ", ".join(check.differences)
            return marked(Mark.WARNING, f"{label} ({differs}): {would} it", indent=1)


def format_unprotected(check: settings.SettingCheck, *, dry_run: bool) -> Text:
    """Return the warning that setting *check* stops protecting some refs."""
    refs = ", ".join(check.unprotected)
    stops = "would stop" if dry_run else "stops"
    return marked(
        Mark.WARNING,
        f"{_SETTING_LABELS[check.kind]} {stops} protecting {refs}: the settings are"
        f" read from the default branch, so merge a change to them before applying it",
        indent=2,
    )


def print_settings(
    reviewed: Sequence[settings.RepositorySettings],
    organization: Sequence[settings.OrganizationCheck],
    *,
    dry_run: bool,
) -> None:
    """Print each repository's settings, then the organization's checks."""
    for found in reviewed:
        name = found.repository.name
        if found.error is not None:
            reason = format_read_error(found.error)
            say(marked(Mark.FAILED, f"{name}: not read, {reason}"))
            continue
        mark = Mark.OK if found.in_place else Mark.FAILED
        say(marked(mark, name))
        for check in found.checks:
            say(format_setting(check, dry_run=dry_run))
            if check.unprotected:
                say(format_unprotected(check, dry_run=dry_run))
    say(
        marked(
            Mark.OK if all(c.passed for c in organization) else Mark.FAILED,
            "organization",
        ),
    )
    for check in organization:
        label = _ORGANIZATION_LABELS[check.kind]
        match check:
            case settings.OrganizationCheck(passed=True):
                say(marked(Mark.OK, f"{label} on every repository", indent=1))
            case settings.OrganizationCheck(error=GitHubError() as error):
                reason = format_read_error(error)
                say(marked(Mark.FAILED, f"{label}: not read, {reason}", indent=1))
            case _:
                where = ", ".join(check.wrong)
                say(
                    marked(
                        Mark.FAILED,
                        f"{label}: {where}, not every repository",
                        indent=1,
                    ),
                )
    say(f"What each setting is for: {SETTINGS_GUIDELINE}")


def settings_json(
    reviewed: Sequence[settings.RepositorySettings],
    organization: Sequence[settings.OrganizationCheck],
    *,
    dry_run: bool,
    failures: dict[str, str],
) -> str:
    """Return the settings found, and each repository's failure to apply, as JSON."""
    return json.dumps(
        {
            "dry_run": dry_run,
            "repositories": [
                {
                    "repository": found.repository.name,
                    "problem": (
                        "" if found.error is None else format_read_error(found.error)
                    ),
                    "in_place": found.in_place,
                    "apply_failure": failures.get(found.repository.name, ""),
                    "settings": [
                        {
                            "setting": str(check.kind),
                            "state": str(check.state),
                            "differences": list(check.differences),
                            "unprotected": list(check.unprotected),
                            "fix": [
                                {
                                    "method": request.method,
                                    "path": request.path,
                                    "gh": settings.gh_command(request),
                                }
                                for request in check.fix
                            ],
                        }
                        for check in found.checks
                    ],
                }
                for found in reviewed
            ],
            "organization": [
                {
                    "check": str(check.kind),
                    "passed": check.passed,
                    "wrong": list(check.wrong),
                    "error": (
                        "" if check.error is None else format_read_error(check.error)
                    ),
                }
                for check in organization
            ],
        },
        indent=2,
    )


def print_audit(reviewed: Sequence[settings.RepositorySettings]) -> None:
    """
    Print, as a shell script, the gh commands that would apply every repository's fixes.

    Each runs as its own `gh api`, in the order applying sends them, under a comment
    naming the repository and the setting, and the refs a fix stops protecting.
    """
    fixes = [(found, check) for found in reviewed for check in found.fixes]
    if not fixes:
        say("Nothing to apply: no gh command to run.")
        return
    say("")
    say("# The gh commands that apply the fixes, in order; each sets a setting.")
    for found, check in fixes:
        say(f"# {found.repository.name}: {_SETTING_LABELS[check.kind]}")
        if check.unprotected:
            say(f"# Stops protecting {', '.join(check.unprotected)}.")
        for request in check.fix:
            say(settings.gh_command(request))


def apply_settings(
    github: GitHub,
    reviewed: Sequence[settings.RepositorySettings],
) -> dict[str, str]:
    """
    Apply each repository's fixes, one repository after the other.

    Return the repositories whose fixes GitHub refused, by name, with why. Applying
    again finishes one that failed partway: every fix sets a setting outright.
    """
    failures: dict[str, str] = {}
    for found in reviewed:
        if not found.fixes:
            continue
        try:
            settings.apply_fixes(github, found.fixes)
        except GitHubError as error:
            failures[found.repository.name] = error.detail
            warn(marked(Mark.FAILED, f"{found.repository.name}: {error.detail}"))
            continue
        changed = ", ".join(_SETTING_LABELS[check.kind] for check in found.fixes)
        say(marked(Mark.OK, f"{found.repository.name}: set {changed}"))
    return failures


def finish_settings(
    reviewed: Sequence[settings.RepositorySettings],
    organization: Sequence[settings.OrganizationCheck],
    *,
    dry_run: bool,
    output: OutputFormat,
    file: Path | None,
    github: GitHub,
    audit: bool = False,
) -> bool:
    """
    Print the settings found, apply the fixes unless *dry_run*, and tell if all is well.

    *audit* prints the gh commands the fixes are instead of applying them, as
    *dry_run* does; JSON output carries them either way.

    Changes nothing when a repository could not be read, so a run either covers every
    repository or none. All is well when nothing was left to fix: nothing drifted under
    *dry_run*, and otherwise every fix applied and no setting waits to be set by hand.
    """
    as_json = output is OutputFormat.JSON
    dry_run = dry_run or audit
    if not as_json:
        print_settings(reviewed, organization, dry_run=dry_run)
        if audit:
            print_audit(reviewed)
    unread = [found for found in reviewed if found.error is not None]
    if unread and not dry_run:
        warn("Changing nothing: every repository must be read first.")
    failures = apply_settings(github, reviewed) if not dry_run and not unread else {}
    if as_json:
        emit(
            settings_json(reviewed, organization, dry_run=dry_run, failures=failures),
            file,
        )
    by_hand = any(
        check.state is settings.SettingState.DRIFT and not check.fix
        for found in reviewed
        for check in found.checks
    )
    drifted = any(found.fixes for found in reviewed)
    return (
        not unread
        and not failures
        and not by_hand
        and not (dry_run and drifted)
        and all(check.passed for check in organization)
    )
