"""
Read JSON with comments, as VSCode and dev containers write their settings.

`.vscode/*.json` and `.devcontainer/devcontainer.json` allow `//` and `/* */` comments
and trailing commas, which the json module rejects. Both are removed outside strings,
so a `//` inside a URL is kept, then the rest is read as JSON.
"""

import json
import re

_TOKEN = re.compile(
    r'(?P<string>"(?:[^"\\]|\\.)*")'
    r"|(?P<line>//[^\n]*)"
    r"|(?P<block>/\*.*?\*/)"
    r"|(?P<comma>,\s*(?=[\]}]))",
    re.DOTALL,
)


def strip(text: str) -> str:
    """Return *text* without its comments and trailing commas, line breaks kept."""

    def keep(match: re.Match[str]) -> str:
        if match["string"] is not None:
            return str(match["string"])
        if match["comma"] is not None:
            return str(match["comma"])[1:]
        return "\n" * match[0].count("\n")

    return _TOKEN.sub(keep, text)


def loads(text: str) -> object:
    """Read *text*, JSON with comments and trailing commas; raises ValueError."""
    return json.loads(strip(text))
