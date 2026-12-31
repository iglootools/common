"""The project's lock files, and the check that each is up to date."""

from iglootools.standards.checks.model import Check, Context, Family, Files
from iglootools.standards.checks.registry.declare import (
    LOCKING,
    command_check,
    iglootools_check,
)


def locks_of(context: Context) -> list[tuple[str, str, str]]:
    """Return each lock the project has: name, its file, what it is made from."""
    return [
        (name, lockfile, manifest)
        for name, lockfile, manifest in (
            ("mise", "mise.lock", "mise.toml"),
            ("uv", "uv.lock", "pyproject.toml"),
            ("build", "build-constraints.txt", "pyproject.toml"),
            ("pnpm", "pnpm-lock.yaml", "package.json"),
        )
        if context.has(lockfile)
    ]


def lint_lock(name: str, lockfile: str, manifest: str) -> Check:
    """Return the check that *lockfile* is what *manifest* makes."""
    description = f"Check that {lockfile} is up to date with {manifest}"
    fix = (Family.LOCK, name)
    files = Files((lockfile, manifest))
    match name:
        case "mise":
            return iglootools_check(
                Family.LINT,
                "lock-mise",
                description,
                "repo",
                "project",
                "lock-mise-check",
                fix=fix,
                files=files,
            )
        case "build":
            return iglootools_check(
                Family.LINT,
                "lock-build",
                description,
                "repo",
                "project",
                "lock-build-check",
                fix=fix,
                needs=LOCKING,
                files=files,
            )
        case "uv":
            return command_check(
                Family.LINT,
                "lock-uv",
                description,
                "uv",
                "lock",
                "--check",
                fix=fix,
                files=files,
            )
        case _:
            return command_check(
                Family.LINT,
                f"lock-{name}",
                description,
                "pnpm",
                "install",
                "--lockfile-only",
                "--frozen-lockfile",
                fix=fix,
                files=files,
            )
