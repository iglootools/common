"""Why the tools cannot work from a pyproject.toml."""

from enum import StrEnum, auto
from pathlib import Path


class ProjectErrorKind(StrEnum):
    """Why the tools cannot work from a pyproject.toml."""

    NO_PYPROJECT = auto()
    NO_PROJECT_NAME = auto()
    INVALID_SETTING = auto()
    UNKNOWN_SETTING = auto()


class ProjectError(ValueError):
    """A pyproject.toml the tools cannot work from."""

    def __init__(
        self,
        kind: ProjectErrorKind,
        path: Path,
        setting: str | None = None,
    ) -> None:
        """Build the error from its kind, the file, and the setting at fault, if any."""
        super().__init__(f"{kind}: {path} {setting or ''}".rstrip())
        self.kind = kind
        self.path = path
        self.setting = setting
