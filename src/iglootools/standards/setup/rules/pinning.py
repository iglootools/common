"""What keeps a tool or an image at the version chosen: locks, release age, digests."""

import re
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import SetValue, SetYamlKey
from iglootools.standards.setup.model import (
    DEVCONTAINER,
    MISE_TOML,
    PNPM_WORKSPACE,
    PYPROJECT,
    Project,
    table,
)
from iglootools.standards.setup.rules.values import line_of, mapping

RELEASE_AGE = timedelta(days=14)
"""The hold on new releases (security.md)."""


RELEASE_AGE_MISE = "14d"


RELEASE_AGE_UV = "14 days"


RELEASE_AGE_PNPM = "20160"
"""The hold, in each tool's spelling: pnpm counts it in minutes."""


_PNPM_RELEASE_AGE = re.compile(r"^minimumReleaseAge:\s*(?P<value>[^#\s]+)")


def check_mise_lockfile(project: Project) -> list[SetupFinding]:
    """Check that a project committing `mise.lock` has mise record every tool in it."""
    if "mise.lock" not in project.tracked:
        return []
    lockfile = table(project.mise, "settings").get("lockfile")
    return (
        []
        if lockfile is True
        else [
            SetupFinding(
                MISE_TOML,
                line_of(project.mise_lines, "[settings]"),
                SetupRule.MISE_LOCKFILE,
                "settings.lockfile",
                expected="true",
                fix=SetValue(("settings", "lockfile"), value=True),
            ),
        ]
    )


def check_release_age(project: Project) -> list[SetupFinding]:
    """
    Check that mise, uv and pnpm resolve no release younger than the hold.

    mise's `minimum_release_age` where the project has a `mise.toml`, uv's
    `exclude-newer` where it has a `uv.lock`, pnpm's `minimumReleaseAge` where it
    tracks a `pnpm-lock.yaml`: Renovate holds its own updates, and these hold the
    ones a person makes with `mise use`, `uv add` or `pnpm add`, and the
    transitive packages a lock refresh pulls in.
    """
    mise = table(project.mise, "settings").get("minimum_release_age")
    uv = table(project.pyproject, "tool", "uv").get("exclude-newer")
    pnpm = next(
        (
            (number, match["value"])
            for number, line in enumerate(project.pnpm_workspace_lines, start=1)
            if (match := _PNPM_RELEASE_AGE.match(line))
        ),
        (1, None),
    )
    return [
        *(
            [
                SetupFinding(
                    MISE_TOML,
                    line_of(project.mise_lines, "[settings]"),
                    SetupRule.RELEASE_AGE,
                    "settings.minimum_release_age",
                    expected=RELEASE_AGE_MISE,
                    fix=SetValue(
                        ("settings", "minimum_release_age"),
                        RELEASE_AGE_MISE,
                    ),
                ),
            ]
            if project.mise and mise != RELEASE_AGE_MISE
            else []
        ),
        *(
            [
                SetupFinding(
                    PYPROJECT,
                    line_of(project.pyproject_lines, "[tool.uv]"),
                    SetupRule.RELEASE_AGE,
                    "tool.uv.exclude-newer",
                    expected=RELEASE_AGE_UV,
                    fix=SetValue(("tool", "uv", "exclude-newer"), RELEASE_AGE_UV),
                ),
            ]
            if project.has_uv_lock and uv != RELEASE_AGE_UV
            else []
        ),
        *(
            [
                SetupFinding(
                    PNPM_WORKSPACE,
                    pnpm[0],
                    SetupRule.RELEASE_AGE,
                    "minimumReleaseAge",
                    expected=RELEASE_AGE_PNPM,
                    fix=SetYamlKey("minimumReleaseAge", RELEASE_AGE_PNPM),
                ),
            ]
            if "pnpm-lock.yaml" in project.tracked and pnpm[1] != RELEASE_AGE_PNPM
            else []
        ),
        *check_release_age_exceptions(project),
    ]


def check_release_age_exceptions(project: Project) -> list[SetupFinding]:
    """
    Check that no `exclude-newer-package` cutoff has outlived the hold.

    A cutoff takes one release early; 14 days after it, the hold lets that release
    through anyway, and the entry only keeps the package's later releases unheld.
    A cutoff that is not a time, such as `false`, is left to review.
    """
    if project.today is None:
        return []
    cutoffs = table(project.pyproject, "tool", "uv").get("exclude-newer-package")
    return (
        [
            SetupFinding(
                PYPROJECT,
                line_of(project.pyproject_lines, "exclude-newer-package"),
                SetupRule.RELEASE_AGE_EXCEPTION,
                f"tool.uv.exclude-newer-package.{package}",
                expected=str(cutoff),
            )
            for package, cutoff in cast("Mapping[str, object]", cutoffs).items()
            if (day := _cutoff_day(cutoff)) is not None
            and day + RELEASE_AGE <= project.today
        ]
        if isinstance(cutoffs, Mapping)
        else []
    )


def _cutoff_day(cutoff: object) -> date | None:
    """Return the UTC day of an RFC 3339 cutoff, or None for anything else."""
    if not isinstance(cutoff, str):
        return None
    try:
        return datetime.fromisoformat(cutoff).astimezone(UTC).date()
    except ValueError:
        return None


_FROM = re.compile(
    r"^\s*FROM\s+(?:--platform=\S+\s+)?(?P<image>\S+)(?:\s+AS\s+(?P<stage>\S+))?",
    re.IGNORECASE,
)


_COPY_FROM = re.compile(r"^\s*COPY\s+(?:.*\s)?--from=(?P<image>\S+)", re.IGNORECASE)


_DIGEST = "@sha256:"


def check_image_digests(project: Project) -> list[SetupFinding]:
    """
    Check that every image a Dockerfile or the dev container names is pinned by digest.

    A Dockerfile's `FROM` and `COPY --from=` name an image, except `scratch`, an
    earlier stage, and a name built from an `ARG`, which only the build resolves.
    """
    return [
        *(
            finding
            for path, text in project.dockerfiles.items()
            for finding in _dockerfile_digests(Path(path), text)
        ),
        *_devcontainer_digest(project),
    ]


def _dockerfile_digests(path: Path, text: str) -> list[SetupFinding]:
    named = [
        (number, match.group("image"), match.groupdict().get("stage"))
        for number, line in enumerate(text.splitlines(), start=1)
        if (match := _FROM.match(line) or _COPY_FROM.match(line)) is not None
    ]
    return [
        SetupFinding(path, number, SetupRule.IMAGE_DIGEST, image)
        for index, (number, image, _) in enumerate(named)
        if _is_unpinned_image(
            image,
            {stage.lower() for _, _, stage in named[:index] if stage is not None},
        )
    ]


def _is_unpinned_image(image: str, stages: set[str]) -> bool:
    return not (
        _DIGEST in image
        or image.lower() == "scratch"
        or image.lower() in stages
        or image.isdigit()
        or "$" in image
    )


def _devcontainer_digest(project: Project) -> list[SetupFinding]:
    image = mapping(project.devcontainer).get("image")
    return (
        [
            SetupFinding(
                DEVCONTAINER,
                line_of(project.devcontainer_lines, '"image"'),
                SetupRule.IMAGE_DIGEST,
                image,
            ),
        ]
        if isinstance(image, str) and _DIGEST not in image and "$" not in image
        else []
    )
