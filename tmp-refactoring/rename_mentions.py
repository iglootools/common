"""
Give the commands their 8.0.0 names wherever this repository mentions them.

It applies the table adopt applies to a project (iglootools.adoption.renames), across
line breaks too, then what only this repository has: names without `iglootools` before
them, arguments in tuples, and the links to a heading that a rename changed.
"""

import ast
import re
import subprocess
import textwrap
from pathlib import Path

from iglootools.adoption.renames import _NEW_NAMES, _NOW_GROUPS
from iglootools.standards.docs.toc import slug

KEPT = re.compile(
    r"^docs/architecture-decision-record\.md$|\.lock$|adoption/(test_)?renames\.py$"
    r"|adoption/test_adopt\.py$|^tmp-refactoring/|^\.claude/(skills|agents|audit)/",
)
WIDTH = 88
GAP = r"(?:[ ]|[ ]*\n[ ]*(?:(?:#|//|-|\*) )?)"
HIDDEN = {
    "python lint": "repo python lint",
    "shell lint": "repo shell lint",
    "mise lock-check": "repo project lock-mise-check",
    "repo lock-build-check": "repo project lock-build-check",
    **{
        f"repo lock-{n}": f"repo project lock-{n}"
        for n in ("mise", "uv", "build", "pnpm")
    },
}
SCOPED = {
    old: new
    for old, new in _NEW_NAMES.items()
    if " " in old and not old.startswith(("common ", "github "))
}


def _guard(old: str) -> str:
    follow = _NOW_GROUPS.get(old)
    return r"(?![\w-])" + (rf"(?!{GAP}(?:{follow})\b)" if follow else "")


def _spread(old: str) -> str:
    return GAP.join(map(re.escape, old.split()))


def _mentions(text: str) -> str:
    for old, new in _NEW_NAMES.items():
        text = re.sub(
            rf"\biglootools({GAP}){_spread(old)}{_guard(old)}",
            rf"iglootools\g<1>{new}",
            text,
        )
    for old, new in SCOPED.items():
        if old == "mise lock-check":
            continue
        text = re.sub(rf"(?<=`){_spread(old)}{_guard(old)}", new, text)
    return text


def _arguments(text: str) -> str:
    for old, new in {**SCOPED, **HIDDEN}.items():
        if old.endswith("adopt-common"):
            continue
        quoted = r'"(,\s*)"'.join(map(re.escape, old.split()))
        if not re.search(rf'"{quoted}"', text):
            continue
        found = re.search(rf'"{quoted}"', text)
        separator = found[1] if found else ", "
        text = re.sub(
            rf'"{quoted}"',
            separator.join(f'"{word}"' for word in new.split()),
            text,
        )
    return text


def _wrap_prose(path: Path) -> None:
    """Wrap again each paragraph where a module's new name made a line too long."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    prose = _prose_lines(text)
    long = next(
        (n for n in sorted(prose) if len(lines[n]) > WIDTH and "http" not in lines[n]),
        None,
    )
    if long is None:
        return
    found = re.match(r"\s*(?:# )?", lines[long])
    prefix = found[0] if found else ""

    def belongs(n: int) -> bool:
        said = lines[n].removeprefix(prefix) if n in prose else ""
        return lines[n].startswith(prefix) and bool(said) and not said[0].isspace()

    first, last = long, long
    while belongs(first - 1):
        first -= 1
    while belongs(last + 1):
        last += 1
    said = " ".join(line.removeprefix(prefix) for line in lines[first : last + 1])
    lines[first : last + 1] = textwrap.wrap(
        said,
        WIDTH,
        initial_indent=prefix,
        subsequent_indent=prefix,
        break_long_words=False,
        break_on_hyphens=False,
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _wrap_prose(path)


def _prose_lines(text: str) -> set[int]:
    """Return the lines, from 0, of the comments and inside the docstrings."""
    return {
        line
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for line in range(node.lineno, (node.end_lineno or 0) - 1)
    } | {n for n, line in enumerate(text.splitlines()) if re.match(r"\s*# ", line)}


def main() -> None:
    """Rename them, in every tracked file but the records of what was."""
    names = subprocess.run(
        ["git", "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    anchors: dict[str, str] = {}
    texts: dict[Path, str] = {}
    for path in (Path(n) for n in names if not KEPT.search(n)):
        try:
            before = path.read_text(encoding="utf-8")
        except UnicodeDecodeError, OSError:
            continue
        after = _mentions(before)
        if path.suffix == ".py" and path.parts[0] in {"src", "tests"}:
            after = _arguments(after)
        texts[path] = after
        if path.suffix == ".md":
            old_heads, new_heads = (
                re.findall(r"^#+ (.+)$", t, re.MULTILINE) for t in (before, after)
            )
            anchors |= {
                slug(o): slug(n)
                for o, n in zip(old_heads, new_heads, strict=True)
                if o != n
            }
    for path, text in texts.items():
        linked = text
        for old, new in anchors.items():
            linked = re.sub(rf"#{re.escape(old)}(?![\w-])", f"#{new}", linked)
        if linked != path.read_text(encoding="utf-8"):
            path.write_text(linked, encoding="utf-8")
            if path.suffix == ".py":
                _wrap_prose(path)


if __name__ == "__main__":
    main()
