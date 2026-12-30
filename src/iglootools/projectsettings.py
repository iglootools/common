"""
Every key a project may write under `[tool.iglootools]` in its pyproject.toml.

SETTINGS is the one list of them: project.py refuses a key it does not hold, and the
settings table in guidelines/project-setup/iglootools-cli.md is generated from it
(`iglootools common settings-table`), so the table names every key the
commands read. Why each default fits most projects, and when to write one, is in that
guideline.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import PurePosixPath
from typing import Any, cast

from iglootools.rules import Rule

CHECK_FAMILIES = ("lint", "fmt", "gen", "lock", "test", "test-quick", "preflight")
"""
The families of checks a project's own commands extend.

`test-quick` commands run with the quick tests, so in both preflights; `preflight`
commands in the full preflight only.
"""

CLEAN = "clean"
"""The own commands `clean --computer` runs."""

DEMO = "demo"
"""The own commands `demo record` runs before it records."""

COMMAND_FAMILIES = (*CHECK_FAMILIES, DEMO, CLEAN)
"""When a project's own commands run, as `[tool.iglootools.commands]` groups them."""

FAMILY = "<family>"
"""A key segment that is one of COMMAND_FAMILIES."""

ANY_NAME = "<name>"
"""A key segment the project names itself, such as a test suite's name."""


class SettingType(StrEnum):
    """The TOML type a setting takes."""

    STRING = auto()
    STRINGS = auto()
    BOOLEAN = auto()
    INTEGER = auto()


@dataclass(frozen=True)
class Setting:
    """
    One key under `[tool.iglootools]`, as the settings table describes it.

    *key* is dotted, with ANY_NAME for a segment the project chooses; *default* and
    *effect* are Markdown, for the table's cells.
    """

    key: str
    type: SettingType
    default: str
    effect: str
    rule: Rule


_LAYOUT = PurePosixPath("guidelines/documentation/layout.md")
_MISE = PurePosixPath("guidelines/project-setup/mise.md")
_CLI_DEMO = PurePosixPath("guidelines/project-setup/cli-demo.md")
_SHARED_WORKFLOWS = PurePosixPath("guidelines/project-setup/shared-workflows.md")

_REFERENCES = Rule(_LAYOUT, "Generate references from the code, and check them")
_CHECKS = Rule(_MISE, "Run the checks through iglootools")
_RUNTIMES = Rule(_MISE, "Declare what the tests can run against as test runtimes")

_OWN_COMMANDS = Rule(
    PurePosixPath("guidelines/project-setup/iglootools-cli.md"),
    "Declare the project's own commands",
)

_RETRIES = Rule(
    _SHARED_WORKFLOWS,
    "Retry a failed scheduled run by its type of failure",
)

SETTINGS: tuple[Setting, ...] = (
    Setting(
        "package",
        SettingType.STRING,
        "`[project] name`, as an import name",
        "The package `docs cli`, `docs depgraph` and the dead-code check work on.",
        _REFERENCES,
    ),
    Setting(
        "docs.cli-module",
        SettingType.STRING,
        "`<package>.cli`",
        "The module holding the Typer app `docs cli` documents.",
        _REFERENCES,
    ),
    Setting(
        "docs.cli-name",
        SettingType.STRING,
        "`[project] name`",
        "The program name the CLI reference documents.",
        _REFERENCES,
    ),
    Setting(
        "docs.cli-reference",
        SettingType.STRING,
        "`docs/cli-reference.md`",
        "Where `docs cli` writes the CLI reference.",
        _REFERENCES,
    ),
    Setting(
        "docs.architecture",
        SettingType.STRING,
        "`docs/architecture.md`",
        "The document whose Module Overview `docs depgraph` regenerates.",
        _REFERENCES,
    ),
    Setting(
        "docs.depgraph-exclude",
        SettingType.STRINGS,
        "none",
        "Modules `docs depgraph` leaves out of the Module Overview.",
        _REFERENCES,
    ),
    Setting(
        "docs.toc-exclude",
        SettingType.STRINGS,
        "none",
        "Globs of the documents `docs toc` gives no table of contents.",
        Rule(
            _LAYOUT,
            "Give every document longer than two screens a generated table of contents",
        ),
    ),
    Setting(
        "docs.lint-exclude",
        SettingType.STRINGS,
        "none",
        "Globs of the documents `docs lint` leaves alone.",
        Rule(_LAYOUT, "Check the documents with `docs lint`"),
    ),
    Setting(
        "git.published",
        SettingType.STRINGS,
        "none",
        "Globs of the files users read, which `lint-commits` fails a `docs:` commit"
        " for changing.",
        Rule(
            PurePosixPath("guidelines/coding/git.md"),
            "Type a change users read as `feat:` or `fix:`, never `docs:`",
        ),
    ),
    Setting(
        "github.release-tag-prefixes",
        SettingType.STRINGS,
        '`["v"]`',
        "The prefixes of the release tags the ruleset `repo github-settings` applies"
        " protects.",
        Rule(
            PurePosixPath("guidelines/project-setup/repository.md"),
            "Protect the default branch and release tags",
        ),
    ),
    Setting(
        "python.dead-code-paths",
        SettingType.STRINGS,
        "the package, `tests` and `tools`, those that exist",
        "What the dead-code check scans.",
        Rule(
            PurePosixPath("guidelines/project-setup/python-tooling.md"),
            "Find unused code with deadcode",
        ),
    ),
    Setting(
        "renovate.presets",
        SettingType.STRINGS,
        "none",
        "The project's own Renovate presets, which `lint-renovate-presets` validates.",
        Rule(
            PurePosixPath("guidelines/project-setup/dependency-automation.md"),
            "Validate and preview the config with Renovate itself",
        ),
    ),
    Setting(
        f"test.suites.{ANY_NAME}.paths",
        SettingType.STRINGS,
        "pytest's own `testpaths`",
        "What the suite runs. Without any suite, one, `pytest`, runs every test.",
        _CHECKS,
    ),
    Setting(
        f"test.suites.{ANY_NAME}.ignore",
        SettingType.STRINGS,
        "none",
        "Paths under those the suite leaves out.",
        _CHECKS,
    ),
    Setting(
        f"test.suites.{ANY_NAME}.workers",
        SettingType.STRING,
        "`auto`",
        "pytest-xdist's `-n`; `0` runs the suite in one process.",
        Rule(
            PurePosixPath("guidelines/project-setup/python-tooling.md"),
            "Run test suites in parallel with pytest-xdist",
        ),
    ),
    Setting(
        f"test.suites.{ANY_NAME}.quick",
        SettingType.BOOLEAN,
        "`false`",
        "Whether `preflight-quick` runs the suite, not only `preflight`.",
        _CHECKS,
    ),
    Setting(
        f"test.suites.{ANY_NAME}.needs",
        SettingType.STRINGS,
        "none",
        "What the suite needs beyond the toolchain, such as `docker`, checked before"
        " any test runs.",
        _CHECKS,
    ),
    Setting(
        f"test.suites.{ANY_NAME}.on-runtime",
        SettingType.BOOLEAN,
        "`false`",
        "Whether the suite runs against a test runtime, which pytest is then told with"
        " `--test-runtime`.",
        _RUNTIMES,
    ),
    Setting(
        f"test.runtimes.{ANY_NAME}.needs",
        SettingType.STRINGS,
        "none",
        "What a suite needs to run on this test runtime, as a suite's `needs`. An"
        " empty table declares a runtime that needs nothing more.",
        _RUNTIMES,
    ),
    Setting(
        "test.default-runtime",
        SettingType.STRING,
        "none; required with `test.runtimes`",
        "The test runtime to use when `--test-runtime` names none.",
        _RUNTIMES,
    ),
    Setting(
        f"commands.{FAMILY}.{ANY_NAME}.run",
        SettingType.STRING,
        "none; required",
        "A command of the project's own, and when iglootools runs it: `<family>` is "
        + ", ".join(f"`{family}`" for family in COMMAND_FAMILIES[:-1])
        + f" or `{COMMAND_FAMILIES[-1]}`.",
        _OWN_COMMANDS,
    ),
    Setting(
        f"commands.{FAMILY}.{ANY_NAME}.description",
        SettingType.STRING,
        "none; required",
        "What that command does, for the lists of checks and tasks.",
        _OWN_COMMANDS,
    ),
    Setting(
        "workflows.hand-written",
        SettingType.STRINGS,
        "none",
        "Workflows common generates that the project writes by hand, which"
        " `github-workflows generate` then leaves alone.",
        Rule(_SHARED_WORKFLOWS, "Generate the callers, and never edit one by hand"),
    ),
    Setting(
        f"workflows.retry.{ANY_NAME}.when",
        SettingType.STRING,
        "none; required",
        "The type of failure retried in the workflow's scheduled runs: `no-runner`,"
        " when GitHub had no runner free, or `failed`, any failure.",
        _RETRIES,
    ),
    Setting(
        f"workflows.retry.{ANY_NAME}.days",
        SettingType.INTEGER,
        "`3`",
        "How many days after its first try such a run is still retried, 6 at most.",
        _RETRIES,
    ),
    Setting(
        f"workflows.retry.{ANY_NAME}.max-retries",
        SettingType.INTEGER,
        'as many as `days` leaves time for; required with `when = "failed"`',
        "How many times one run is retried, 50 at most.",
        _RETRIES,
    ),
    Setting(
        "demo.script",
        SettingType.STRING,
        "`demo/demo.sh`",
        "The script `demo record` runs; a project that tracks it gets `demo.yml`.",
        Rule(_CLI_DEMO, "Script the session; do not record it by hand"),
    ),
    Setting(
        "demo.recording",
        SettingType.STRING,
        "`demo/demo.cast`",
        "Where `demo record` writes the cast.",
        Rule(_CLI_DEMO, "Record with `iglootools demo record`, with the tools pinned"),
    ),
    Setting(
        "demo.window-size",
        SettingType.STRING,
        "`160x45`",
        "The terminal size `demo record` records at.",
        Rule(_CLI_DEMO, "Record with `iglootools demo record`, with the tools pinned"),
    ),
    Setting(
        "demo.workflow",
        SettingType.STRING,
        "`demo.yml`",
        "The workflow whose newest successful run `demo upload` takes the cast from.",
        Rule(_CLI_DEMO, "Publish from a machine that can reach asciinema.org"),
    ),
    Setting(
        "demo.artifact",
        SettingType.STRING,
        "`demo-recording`",
        "The artifact of that run holding the cast.",
        Rule(_CLI_DEMO, "Publish from a machine that can reach asciinema.org"),
    ),
    Setting(
        "demo.cast",
        SettingType.STRING,
        "`demo.cast`",
        "The cast's file name in the artifact.",
        Rule(_CLI_DEMO, "Publish from a machine that can reach asciinema.org"),
    ),
    Setting(
        "demo.readme",
        SettingType.STRING,
        "`README.md`",
        "The document whose embed `demo upload` points at the new recording.",
        Rule(_CLI_DEMO, "Embed the cast at the top of the README"),
    ),
    Setting(
        "demo.apt-packages",
        SettingType.STRINGS,
        "the shared demo workflow's",
        "The system packages the demo needs in CI, `[]` for none.",
        Rule(_SHARED_WORKFLOWS, "Call the shared demo recorder"),
    ),
    Setting(
        "links.paths",
        SettingType.STRINGS,
        "every Markdown file",
        "Globs of the files the shared link checker checks.",
        Rule(_SHARED_WORKFLOWS, "Call the shared link checker instead of copying it"),
    ),
)


class KeyProblemKind(StrEnum):
    """What is wrong with a key under `[tool.iglootools]`."""

    UNKNOWN = auto()
    """No setting has this key, nor starts with it."""
    NOT_A_TABLE = auto()
    """Settings start with this key, so it holds a table, but it holds a value."""


@dataclass(frozen=True)
class KeyProblem:
    """A key under `[tool.iglootools]` that no setting accounts for."""

    kind: KeyProblemKind
    key: str
    """Dotted, from `[tool.iglootools]`: `docs.toc-exclud`."""


_SETTING_PATHS = tuple(tuple(setting.key.split(".")) for setting in SETTINGS)


def find_key_problems(table: Mapping[str, object]) -> tuple[KeyProblem, ...]:
    """
    Return each key of *table*, the `[tool.iglootools]` table, that SETTINGS lacks.

    Only the keys are checked: the value of a known setting is left to its reader,
    which knows its type. In key order, depth first.
    """
    return _problems(table, ())


def _problems(
    table: Mapping[str, object],
    prefix: tuple[str, ...],
) -> tuple[KeyProblem, ...]:
    return tuple(
        problem
        for key, value in table.items()
        for problem in _problems_at((*prefix, key), value)
    )


def _problems_at(path: tuple[str, ...], value: object) -> tuple[KeyProblem, ...]:
    dotted = ".".join(path)
    match _is_setting(path), _starts_a_setting(path), value:
        case True, _, _:
            return ()
        case False, True, dict():
            return _problems(cast("dict[str, Any]", value), path)
        case False, True, _:
            return (KeyProblem(KeyProblemKind.NOT_A_TABLE, dotted),)
        case _:
            return (KeyProblem(KeyProblemKind.UNKNOWN, dotted),)


def _matches(path: tuple[str, ...], pattern: tuple[str, ...]) -> bool:
    return len(path) == len(pattern) and all(
        _fits(segment, expected)
        for segment, expected in zip(path, pattern, strict=True)
    )


def _fits(segment: str, expected: str) -> bool:
    return (
        segment in COMMAND_FAMILIES
        if expected == FAMILY
        else expected in (ANY_NAME, segment)
    )


def _is_setting(path: tuple[str, ...]) -> bool:
    return any(_matches(path, pattern) for pattern in _SETTING_PATHS)


def _starts_a_setting(path: tuple[str, ...]) -> bool:
    return any(
        len(pattern) > len(path) and _matches(path, pattern[: len(path)])
        for pattern in _SETTING_PATHS
    )
