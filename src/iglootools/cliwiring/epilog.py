"""Name the guideline sections a command applies at the end of its --help."""

from pathlib import PurePosixPath

from rich.markup import escape

from iglootools.foundation.rules import Rule

RULES_HEADER = "Rules, in iglootools/common:"


_RULE_SEPARATOR = " › "


def rules_epilog(*rules: Rule) -> str:
    """
    Return the epilog that ends a command's --help with the sections it applies.

    Click's no-rewrap marker, a backspace alone on the first line, keeps the lines
    apart, and the escaping keeps Rich from reading a heading's `[tool.iglootools]` as
    markup and dropping it. The command table reads the rules back with
    parse_rules_epilog.
    """
    return "\n".join(
        [
            "\b",
            RULES_HEADER,
            *(
                f"  {rule.document}{_RULE_SEPARATOR}{escape(rule.heading)}"
                for rule in rules
            ),
        ],
    )


def parse_rules_epilog(epilog: str) -> tuple[Rule, ...]:
    """Return the rules an epilog from rules_epilog names; none for any other text."""
    lines = epilog.splitlines()
    if RULES_HEADER not in lines:
        return ()
    else:
        return tuple(
            Rule(PurePosixPath(document), heading.replace("\\[", "["))
            for document, heading in (
                line.strip().split(_RULE_SEPARATOR, 1)
                for line in lines[lines.index(RULES_HEADER) + 1 :]
                if _RULE_SEPARATOR in line
            )
        )
