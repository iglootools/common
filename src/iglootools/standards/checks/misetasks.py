"""
The mise tasks that run the checks, one alias per check, group and family, and reports.

They are generated into mise.toml between two marker comments, from the checks that
apply, so `mise run lint-types` runs `iglootools repo checks lint types` in every
project that has it, and a check added to iglootools reaches every project with its
alias when the project adopts the release (mise.md › Run the checks through iglootools).
The project's own tasks stay outside the markers, by hand.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise, takewhile

from iglootools.project.taskblock import (
    BEGIN_MARKER,
    BEGIN_PREFIX,
    END_MARKER,
    TASK_HEADER,
)
from iglootools.standards.checks.model import Check, Context, Family, groups, task_name

COMMAND = "uv run --no-sync iglootools"

OBSOLETE = frozenset(
    {
        "lint-toolchain",
        "lint-fmt",
        "lint-lock",
        "lint-renovate",
        "lint-eslint",
        "fmt-eslint",
        "lint-types",
        "reference-doc",
    },
)
"""
Hand-written tasks the generated ones replace without always taking their name.

A group of one check gets no task of its own (`lint-fmt` with dprint alone), and some
checks were renamed (`lint-renovate` is `lint-renovate-config`, a pnpm project's
`lint-types` is `lint-typecheck`, `reference-doc` is `gen`), so these go with the rest
when the block is first added, unless a generated task takes the name.
"""

_FAMILY_DESCRIPTIONS = {
    Family.LINT: "Run every lint",
    Family.FMT: "Format every file (rewrites files; lint verifies only)",
    Family.GEN: "Regenerate every generated file and section",
    Family.LOCK: "Regenerate every lock file",
    Family.TEST: "Run every test",
}


@dataclass(frozen=True)
class Alias:
    """A generated mise task: its name, description and command."""

    name: str
    description: str
    run: str


def aliases(checks: Sequence[Check]) -> list[Alias]:
    """Return the tasks for *checks*: the preflights, each family, group and check."""
    return [
        Alias(
            "preflight",
            "Run every lint and every test (what CI runs)",
            f"{COMMAND} repo checks preflight",
        ),
        Alias(
            "preflight-quick",
            "Run every lint and the quick tests (before each commit)",
            f"{COMMAND} repo checks preflight --quick",
        ),
        *(
            alias
            for family, description in _FAMILY_DESCRIPTIONS.items()
            for alias in _family_aliases(checks, family, description)
        ),
    ]


def _family_aliases(
    checks: Sequence[Check],
    family: Family,
    description: str,
) -> list[Alias]:
    """Return the tasks of one *family*: its own, its groups' and its checks'."""
    members = [check for check in checks if check.family == family]
    if not members:
        return []
    return [
        Alias(family, description, f"{COMMAND} repo checks {family}"),
        *(
            Alias(
                f"{family}-{prefix}",
                "Run " + ", ".join(check.task for check in grouped),
                f"{COMMAND} repo checks {family} {prefix}",
            )
            for prefix, grouped in groups(list(checks), family).items()
        ),
        *(
            Alias(
                task_name(family, check.name),
                check.description
                + (
                    f" (fix with `mise run {task_name(*check.fix)}`)"
                    if check.fix is not None
                    else ""
                ),
                f"{COMMAND} repo checks {family} {check.name}",
            )
            for check in members
        ),
    ]


def reports(context: Context) -> list[Alias]:
    """Return the tasks that only print, in no family, for the project's files."""
    return (
        [
            Alias(
                "renovate-dry-run",
                "List the updates Renovate would propose, from this checkout, without"
                " writing anything",
                f"{COMMAND} repo pull-requests renovate-dry-run",
            ),
        ]
        if context.has("renovate.json")
        else []
    )


def render(tasks: Sequence[Alias]) -> str:
    """Return the block of *tasks*, markers included, ending with a newline."""
    tables = "\n".join(
        f"[tasks.{alias.name}]\n"
        f"description = {_string(alias.description)}\n"
        f"run = {_string(alias.run)}\n"
        for alias in tasks
    )
    return f"{BEGIN_MARKER}\n\n{tables}\n{END_MARKER}\n"


def _string(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def splice(document: str, block: str, names: Sequence[str]) -> str:
    """
    Return mise.toml *document* with *block* between its markers.

    Outside them, each task table *names* lists is removed, with the comment right above
    it: TOML refuses a file that defines a task twice. Without the markers, so is each
    one OBSOLETE lists, and the block is added at the end: how a project's hand-written
    tasks become the generated ones.
    """
    begin = document.find(BEGIN_PREFIX)
    end = document.find(END_MARKER)
    if begin != -1 and end > begin:
        after = end + len(END_MARKER)
        if document[after : after + 1] == "\n":
            after += 1
        above = _without_tables(document[:begin], set(names))
        below = _without_tables(document[after:], set(names))
        return "".join(
            [
                document[:begin]
                if above == document[:begin]
                else _ended(above, "\n\n"),
                block,
                document[after:] if below == document[after:] else _ended(below, "\n"),
            ],
        )
    kept = _without_tables(document, {*names, *OBSOLETE})
    return kept.rstrip("\n") + "\n\n" + block


def _ended(text: str, ending: str) -> str:
    """Return *text* with *ending* in place of its last newlines, empty if it is."""
    kept = text.rstrip("\n")
    return kept + ending if kept else ""


def _without_tables(document: str, names: set[str]) -> str:
    lines = document.split("\n")
    headers = [i for i, line in enumerate(lines) if line.startswith("[")]
    drop = {
        i
        for header, following in pairwise([*headers, len(lines)])
        if (match := TASK_HEADER.match(lines[header])) is not None
        and match["name"] in names
        for i in range(
            header - _comments_above(lines, header),
            following - _comments_above(lines, following),
        )
    }
    kept = [line for i, line in enumerate(lines) if i not in drop]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept))


def _comments_above(lines: Sequence[str], index: int) -> int:
    """Return how many comment lines sit right above the line at *index*."""
    above = takewhile(lambda line: line.startswith("#"), reversed(lines[:index]))
    return len(list(above))
