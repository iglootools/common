"""
The rules `repo checks lint python` checks, with the sections they enforce.

`iglootools common guidelines rule-tables` generates its table in the guidelines from
these rows.
Each note is the table's cell as written, its links' targets `({0})`, `({1})` and
so on, the rules in their order.
"""

from iglootools.foundation.rules import CodeRow, section
from iglootools.standards.python.codelint import CodeRule

CODE_RULE_ROWS: tuple[CodeRow, ...] = (
    CodeRow(
        (CodeRule.FROZEN_DATACLASS,),
        (
            section(
                "guidelines/coding/python.md",
                "Freeze every data class, but write exceptions as plain classes",
            ),
        ),
        "[Freeze every data class]({0}), an exception's excepted",
    ),
    CodeRow(
        (CodeRule.EXIT_CODE,),
        (section("guidelines/coding/cli.md", "Exit with 0, 1 or 2"),),
        (
            "[Exit with 0, 1 or 2]({0}), for a literal code given to `typer.Exit`, "
            "`sys.exit` or `SystemExit`"
        ),
    ),
    CodeRow(
        (CodeRule.NETWORK_TIMEOUT,),
        (
            section(
                "guidelines/cross-cutting-concerns/resilience.md",
                (
                    "Bound every network operation with a timeout, and retry only where"
                    " the context calls for it"
                ),
            ),
        ),
        (
            "[Bound every network operation with a timeout]({0}), for `urlopen`, "
            "`socket.create_connection` and `http.client`'s connections; ruff's `S113` "
            "covers `requests`"
        ),
    ),
    CodeRow(
        (CodeRule.OUTPUT_OPTION,),
        (
            section(
                "guidelines/coding/cli.md",
                (
                    "Select the output format with `-o/--output`, and write a file with"
                    " `-f/--file`"
                ),
            ),
        ),
        (
            "[Select the output format with `-o/--output`]({0}), for an `Option` "
            "declaring `--output` or `--file`"
        ),
    ),
    CodeRow(
        (CodeRule.UNDECLARED_IMPORT,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Import only what the published package declares",
            ),
        ),
        (
            "[Import only what the published package declares]({0}), for the package's "
            "own files, except under `if TYPE_CHECKING`"
        ),
    ),
)
