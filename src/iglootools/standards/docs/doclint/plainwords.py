"""
The inflated words writing.md asks to replace.

writing.md › Write plainly, in short sentences and common words.
"""

import re
from pathlib import Path

from iglootools.standards.docs.doclint.markdown import without_code_spans
from iglootools.standards.docs.doclint.model import DocFinding, DocRule, Docs
from iglootools.standards.docs.toc import outside_fences

INFLATED_WORDS = (
    "leverage",
    "leverages",
    "leveraged",
    "leveraging",
    "utilize",
    "utilizes",
    "utilized",
    "utilizing",
    "utilise",
    "utilises",
    "utilised",
    "utilising",
    "delve",
    "delves",
    "delving",
    "seamless",
    "seamlessly",
    "robust",
    "robustly",
    "comprehensive",
    "comprehensively",
    "crucial",
    "crucially",
    "pivotal",
    "paramount",
    "streamline",
    "streamlines",
    "streamlined",
    "empower",
    "empowers",
    "holistic",
    "synergy",
    "cutting-edge",
    "tapestry",
    "myriad",
    "plethora",
    "meticulous",
    "meticulously",
    "in order to",
    "it's worth noting",
    "it is worth noting",
    "a testament to",
)
"""The words and phrases writing.md asks to replace or drop, in any form listed."""


_INFLATED = re.compile(
    r"(?<![\w-])(?:"
    + "|".join(re.escape(word).replace("'", "['\u2019]") for word in INFLATED_WORDS)
    + r")(?![\w-])",
    re.IGNORECASE,
)


_HTML_COMMENT = re.compile(r"<!--.*?-->")


_LINK_TARGET = re.compile(r"\]\([^)]*\)")


def check_plain_words(docs: Docs) -> list[DocFinding]:
    """
    Report each inflated word or phrase in the prose, outside code and comments.

    Link targets are left out too: a URL is not prose.
    """
    return [
        DocFinding(Path(path), number, DocRule.PLAIN_WORDS, match[0])
        for path, text in docs.files.items()
        for number, line in enumerate(outside_fences(text.splitlines()), start=1)
        for match in _INFLATED.finditer(_prose(line))
    ]


def _prose(line: str) -> str:
    visible = _HTML_COMMENT.sub(" ", without_code_spans(line))
    return _LINK_TARGET.sub("]", visible)
