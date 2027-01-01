"""The checks of the fmt family, in the order they run."""

from iglootools.projectfacts.owncommands import in_environment
from iglootools.standards.checks.model import (
    Check,
    Context,
    Family,
)
from iglootools.standards.checks.registry.declare import (
    DPRINT_FILES,
    PYTHON_FILES,
    RUMDL_FILES,
    command_check,
)


def fmt_checks(context: Context) -> list[Check]:
    """Return the formatters that apply to the project."""
    return [
        *(
            [
                # Sorting imports is a lint rule (I001) to ruff, not formatting, so
                # `ruff format` alone leaves it for lint-ruff to report.
                command_check(
                    Family.FMT,
                    "ruff-imports",
                    "Sort the Python imports with ruff",
                    *in_environment("ruff", "check", "--select", "I", "--fix", "."),
                    files=PYTHON_FILES,
                ),
                command_check(
                    Family.FMT,
                    "ruff",
                    "Format the Python with ruff",
                    *in_environment("ruff", "format", "."),
                    files=PYTHON_FILES,
                ),
            ]
            if context.is_python
            else []
        ),
        *(
            [
                command_check(
                    Family.FMT,
                    "eslint",
                    "Fix what ESLint can",
                    "pnpm",
                    "lint",
                    "--fix",
                ),
            ]
            if "lint" in context.scripts
            else []
        ),
        *(
            [
                command_check(
                    Family.FMT,
                    "dprint",
                    "Format the JSON, TOML, YAML and Dockerfiles with dprint",
                    "dprint",
                    "fmt",
                    files=DPRINT_FILES,
                ),
            ]
            if context.has("dprint.json")
            else []
        ),
        command_check(
            Family.FMT,
            "rumdl",
            "Format the Markdown with rumdl",
            "rumdl",
            "fmt",
            ".",
            files=RUMDL_FILES,
        ),
    ]
