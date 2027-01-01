"""What the documentation rules judge, and what they find."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path, PurePosixPath

from iglootools.projectfacts.shipped import NOTHING_SHIPPED, Shipped


class DocRule(StrEnum):
    """A rule of the documentation guidelines a project's Markdown breaks."""

    REQUIRED_DOC = auto()
    GUIDELINES_FORM = auto()
    TEMPLATE_SECTIONS = auto()
    EXCEPTION_SHAPE = auto()
    AGENTS_MD_SIZE = auto()
    AGENTS_MD_IMPORT = auto()
    DOC_TRIO = auto()
    ADR_SHAPE = auto()
    ADR_APPEND_ONLY = auto()
    RULE_WHY = auto()
    RULE_CHECKED = auto()
    BROKEN_LINK = auto()
    SELF_LINK = auto()
    PLAIN_WORDS = auto()
    INVALID_IGNORE = auto()


@dataclass(frozen=True)
class DocFinding:
    """
    A broken rule, at a line (1-based) of a file relative to the project's root.

    *subject* is what the rule found (a document, a heading, a link), and *expected*
    what it should be, when the rule knows.
    """

    path: Path
    line: int
    rule: DocRule
    subject: str
    expected: str | None = None


COMMON_PACKAGE = "iglootools"
"""The name of common's own package, whose guidelines are the shared ones."""

AGENTS_MD = "AGENTS.md"


CONTRIBUTING = "CONTRIBUTING.md"


README = "README.md"


ADR = "docs/architecture-decision-record.md"


ENTRY_FILES = ("docs/guidelines.md", "docs/guidelines/README.md")


TESTING = "docs/guidelines/testing.md"
"""The project's testing strategy (documents/testing.md)."""


CLI_REFERENCE = "docs/cli-reference.md"


ARCHITECTURE = "docs/architecture.md"


@dataclass(frozen=True)
class Docs:
    """A project's Markdown, and what the rules read about the project around it."""

    files: Mapping[str, str]
    """Every tracked Markdown file, by its path relative to the root, to its text."""
    tracked: frozenset[str]
    """Every tracked file."""
    is_common: bool = False
    repository: str | None = None
    """The project's `owner/name` on GitHub, when its origin says."""
    adr_on_default_branch: str | None = None
    """The decision log as the default branch has it, None when it has none."""
    shipped: Shipped = NOTHING_SHIPPED
    """The command and the modules the project ships, which call for a document each."""
    cli_reference: str = CLI_REFERENCE
    """The path of the command reference, which the settings may place elsewhere."""
    architecture: str = ARCHITECTURE
    """The path of the architecture document, which the settings may move too."""


def read_docs(
    root: Path,
    tracked: Iterable[str],
    *,
    is_common: bool,
    repository: str | None,
    adr_on_default_branch: str | None,
    shipped: Shipped = NOTHING_SHIPPED,
    cli_reference: str = CLI_REFERENCE,
    architecture: str = ARCHITECTURE,
    exclude: Sequence[str] = (),
) -> Docs:
    """
    Read the tracked Markdown under *root*, less what matches an *exclude* glob.

    An excluded file is still a link's valid target, but its own links and shape go
    unchecked: a site's pages, whose links are the site's routes.
    """
    paths = frozenset(tracked)
    return Docs(
        files={
            path: (root / path).read_text(encoding="utf-8")
            for path in sorted(paths)
            if path.endswith(".md")
            and (root / path).is_file()
            and not any(PurePosixPath(path).full_match(glob) for glob in exclude)
        },
        tracked=paths,
        is_common=is_common,
        repository=repository,
        adr_on_default_branch=adr_on_default_branch,
        shipped=shipped,
        cli_reference=cli_reference,
        architecture=architecture,
    )


def entry_file(docs: Docs) -> str | None:
    """Return the project's guidelines entry file, None when it has none."""
    return next((path for path in ENTRY_FILES if path in docs.files), None)
