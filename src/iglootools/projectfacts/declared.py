"""
Every key a project may write under `[tool.iglootools]` in its pyproject.toml.

SETTINGS is the one list of them: iglootools.projectfacts.keyproblems refuses a key it
does not hold, and the settings table in guidelines/project-setup/iglootools-cli.md is
generated from it (`iglootools common guidelines settings-table`), so the table names
every key the commands read. Why each default fits most projects, and when to write one,
is in that guideline.
"""

from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import PurePosixPath

from iglootools.foundation.rules import Rule

CHECK_FAMILIES = ("lint", "fmt", "gen", "lock", "test", "test-quick", "preflight")
"""
The families of checks a project's own commands extend.

`test-quick` commands run with the quick tests, so in both preflights; `preflight`
commands in the full preflight only.
"""

CLEAN = "clean"
"""The own commands `clean --computer` runs."""

DEMO = "demo"
"""The own commands `repo demo record` runs before it records."""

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
        "The package `repo docs cli`, `repo docs depgraph` and the dead-code check work"
        " on.",
        _REFERENCES,
    ),
    Setting(
        "docs.cli-module",
        SettingType.STRING,
        "`<package>.cli`",
        "The module holding the Typer app `repo docs cli` documents.",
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
        "Where `repo docs cli` writes the CLI reference.",
        _REFERENCES,
    ),
    Setting(
        "docs.architecture",
        SettingType.STRING,
        "`docs/architecture.md`",
        "The document whose Module Overview `repo docs depgraph` regenerates.",
        _REFERENCES,
    ),
    Setting(
        "docs.depgraph-exclude",
        SettingType.STRINGS,
        "none",
        "Modules `repo docs depgraph` leaves out of the Module Overview.",
        _REFERENCES,
    ),
    Setting(
        "docs.toc-exclude",
        SettingType.STRINGS,
        "none",
        "Globs of the documents `repo docs toc` gives no table of contents.",
        Rule(
            _LAYOUT,
            "Give every document longer than two screens a generated table of contents",
        ),
    ),
    Setting(
        "docs.lint-exclude",
        SettingType.STRINGS,
        "none",
        "Globs of the documents `repo docs lint` leaves alone.",
        Rule(_LAYOUT, "Check the documents with `repo docs lint`"),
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
        "The prefixes of the release tags the ruleset `repo github-settings apply` sets"
        " protects.",
        Rule(
            PurePosixPath("guidelines/project-setup/repository.md"),
            "Protect the default branch and release tags",
        ),
    ),
    Setting(
        "github.public-images",
        SettingType.STRINGS,
        "none",
        "The images the project publishes to `ghcr.io/<owner>/` for anyone to pull,"
        " by name, such as `nbkp-demo`. `repo github-settings apply` checks that they"
        " are public.",
        Rule(
            PurePosixPath("guidelines/project-setup/repository.md"),
            "Make each published image public, and list it",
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
        "Whether `preflight --quick` runs the suite, not only the full `preflight`.",
        _CHECKS,
    ),
    Setting(
        f"test.suites.{ANY_NAME}.needs",
        SettingType.STRINGS,
        "none",
        "What the suite needs beyond the toolchain, checked before any test runs:"
        " `docker` is the only value.",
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
        " `repo github-workflows generate` then leaves alone.",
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
        "The script `repo demo record` runs; a project that tracks it gets `demo.yml`.",
        Rule(_CLI_DEMO, "Script the session; do not record it by hand"),
    ),
    Setting(
        "demo.recording",
        SettingType.STRING,
        "`demo/demo.cast`",
        "Where `repo demo record` writes the cast.",
        Rule(
            _CLI_DEMO,
            "Record with `iglootools repo demo record`, with the tools pinned",
        ),
    ),
    Setting(
        "demo.window-size",
        SettingType.STRING,
        "`160x45`",
        "The terminal size `repo demo record` records at.",
        Rule(
            _CLI_DEMO,
            "Record with `iglootools repo demo record`, with the tools pinned",
        ),
    ),
    Setting(
        "demo.workflow",
        SettingType.STRING,
        "`demo.yml`",
        "The workflow whose run `repo demo publish` takes the cast from, and starts"
        " when there is none.",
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
        "The document whose embed `repo demo publish` points at the new recording.",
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
