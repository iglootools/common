"""
The documents a project has, where they are, and how three of them link.

layout.md › Write the documents the project's shape calls for, and Keep the project's
guidelines at conventional paths; documents/domain-architecture-internals.md.
"""

import re
from pathlib import Path, PurePosixPath

from iglootools.standards.docs.doclint.markdown import sections
from iglootools.standards.docs.doclint.model import (
    AGENTS_MD,
    CONTRIBUTING,
    ENTRY_FILES,
    README,
    TESTING,
    DocFinding,
    DocRule,
    Docs,
)

ALWAYS = (
    README,
    CONTRIBUTING,
    AGENTS_MD,
    "docs/setup-development-environment.md",
    "docs/building-and-testing.md",
)
"""The documents every project has (layout.md › Write the documents …)."""


RELEASING = "docs/releasing-and-publishing.md"


_TEST_FILE = re.compile(
    r"(?:^|/)tests?/|(?:^|/)test_[^/]*\.py$|_test\.py$|\.(?:test|spec)\.[^/.]+$",
)
"""A path git tracks that holds tests: under `tests/` or `test/`, or named as one."""


RELEASE_WORKFLOWS = (".github/workflows/release.yml", ".github/workflows/publish.yml")


TRIO = ("docs/domain.md", "docs/architecture.md", "docs/internals.md")


GLOSSARY = "Glossary"


def check_required(docs: Docs) -> list[DocFinding]:
    """
    Check that the documents every project has, and those it calls for, exist.

    Common needs no CLI reference: guidelines/iglootools-usage.md lists its commands.
    """
    entry = [] if docs.is_common else [" or ".join(ENTRY_FILES)]
    releasing = (
        [RELEASING] if any(path in docs.tracked for path in RELEASE_WORKFLOWS) else []
    )
    testing = [] if docs.is_common or not has_tests(docs) else [TESTING]
    wanted = [*ALWAYS, *releasing, *testing]
    missing = [
        *(path for path in wanted if path not in docs.files),
        *(path for path in _called_for_by_code(docs) if path not in docs.tracked),
    ]
    no_entry = [
        names for names in entry if not any(p in docs.files for p in ENTRY_FILES)
    ]
    return [
        DocFinding(Path(name.split(" or ")[0]), 1, DocRule.REQUIRED_DOC, name)
        for name in [*missing, *no_entry]
    ]


def _called_for_by_code(docs: Docs) -> list[str]:
    """Return the documents the project's own command and modules call for."""
    return [
        *([docs.cli_reference] if docs.shipped.commands and not docs.is_common else []),
        *([docs.architecture] if len(docs.shipped.modules) > 1 else []),
    ]


def check_guidelines_form(docs: Docs) -> list[DocFinding]:
    """
    Check that no guidelines take both forms: a `guidelines.md` beside a `guidelines/`.

    The file is reported, and the directory's `README.md` is where it belongs.
    """
    if docs.is_common:
        return []
    return [
        DocFinding(
            Path(path),
            1,
            DocRule.GUIDELINES_FORM,
            path,
            expected=f"{directory}/{README}",
        )
        for path in sorted(docs.files)
        if PurePosixPath(path).name == "guidelines.md"
        for directory in [path.removesuffix(".md")]
        if any(other.startswith(f"{directory}/") for other in docs.tracked)
    ]


def has_tests(docs: Docs) -> bool:
    """Tell whether git tracks a test file in the project."""
    return any(_TEST_FILE.search(path) for path in docs.tracked)


def check_trio(docs: Docs) -> list[DocFinding]:
    """
    Check that domain, architecture and internals link each other from the opening.

    domain.md also ends with its glossary.
    """
    present = [path for path in TRIO if path in docs.files]
    unlinked = [
        DocFinding(
            Path(path),
            1,
            DocRule.DOC_TRIO,
            PurePosixPath(other).name,
            expected="a link in the opening",
        )
        for path in present
        for opening in [docs.files[path].split("\n## ", 1)[0]]
        for other in present
        if other != path and PurePosixPath(other).name not in opening
    ]
    last = sections(docs.files.get(TRIO[0], ""))[-1:]
    unended = [
        DocFinding(
            Path(TRIO[0]),
            line,
            DocRule.DOC_TRIO,
            title,
            expected=f"## {GLOSSARY} last",
        )
        for line, title in last
        if title != GLOSSARY
    ]
    return [*unlinked, *unended]
