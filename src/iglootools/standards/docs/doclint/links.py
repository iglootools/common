"""
The links between documents: each reaches a file, and a heading in it.

layout.md › Link with relative paths; writing.md › Give each fact one home.
"""

import posixpath
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from iglootools.standards.docs.doclint.markdown import SCHEME, anchors, link_targets
from iglootools.standards.docs.doclint.model import README, DocFinding, DocRule, Docs


def check_links(docs: Docs) -> list[DocFinding]:
    """
    Check every relative link: its file is tracked, and its anchor is a heading's.

    A link to this repository by its GitHub URL is reported too, outside README.md,
    which PyPI also renders.
    """
    directories = {posixpath.dirname(path) for path in docs.tracked} | {
        parent.as_posix()
        for path in docs.tracked
        for parent in PurePosixPath(path).parents
    }
    offered = {
        path: {anchor.lower() for anchor in anchors(text)}
        for path, text in docs.files.items()
    }
    return [
        finding
        for path, text in docs.files.items()
        for line, target in link_targets(text)
        if (
            finding := _check_link(
                docs,
                path,
                line,
                target,
                directories=directories,
                offered=offered,
            )
        )
        is not None
    ]


def _check_link(
    docs: Docs,
    path: str,
    line: int,
    target: str,
    *,
    directories: set[str],
    offered: Mapping[str, set[str]],
) -> DocFinding | None:
    if SCHEME.match(target):
        return _self_link(docs, path, line, target)
    file_part, _, fragment = target.partition("#")
    if not file_part:
        resolved = path
    else:
        base = "" if file_part.startswith("/") else posixpath.dirname(path)
        resolved = posixpath.normpath(
            posixpath.join(base, unquote(file_part).lstrip("/")),
        )
        if resolved.startswith(".."):
            return None
        if resolved not in docs.tracked and resolved.rstrip("/") not in directories:
            return DocFinding(Path(path), line, DocRule.BROKEN_LINK, target)
    if not fragment or not resolved.endswith(".md") or resolved not in docs.files:
        return None
    if unquote(fragment).lower() in offered[resolved]:
        return None
    return DocFinding(
        Path(path),
        line,
        DocRule.BROKEN_LINK,
        target,
        expected="a heading of the target",
    )


def _self_link(docs: Docs, path: str, line: int, target: str) -> DocFinding | None:
    if docs.repository is None or PurePosixPath(path).name == README:
        return None
    prefix = f"https://github.com/{docs.repository}/"
    if not target.startswith((f"{prefix}blob/", f"{prefix}tree/")):
        return None
    return DocFinding(
        Path(path),
        line,
        DocRule.SELF_LINK,
        target,
        expected="a relative path",
    )
