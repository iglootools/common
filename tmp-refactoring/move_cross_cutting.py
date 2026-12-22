"""
Move general.md's cross-cutting sections into guidelines/cross-cutting-concerns/.

Run from the repository root, on the commit before the move:

    python3 tmp-refactoring/move_cross_cutting.py

Each moved `## Group` keeps its `### rules` verbatim. Links inside the moved text are
rebased from coding/ to cross-cutting-concerns/ (the same depth, so only sibling and
in-file links change), and every link elsewhere in the repository that pointed at a
moved anchor of general.md is pointed at its new file. The new files' openings are
written by hand afterwards, and their tables of contents by `mise run gen`.
"""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

GENERAL = Path("guidelines/coding/general.md")
TARGET_DIR = Path("guidelines/cross-cutting-concerns")


@dataclass(frozen=True)
class Move:
    """Where one of general.md's groups goes: a file, and its group heading there."""

    file: str
    title: str
    group: str | None


MOVES = {
    "Errors": Move("error-handling.md", "Error Handling", None),
    "Failure and Recovery": Move("resilience.md", "Resilience", None),
    "Encoding": Move("encoding-and-time.md", "Encoding and Time", None),
    "Security": Move("security.md", "Security", "Secrets"),
    "Version Management": Move("security.md", "Security", "Supply Chain"),
}
CODING_FILES = ("general.md", "python.md", "cli.md", "testing.md", "git.md")
LINK = re.compile(r"\]\(([^)\s]+)\)")
GENERAL_LINK = re.compile(r"((?:[\w./-]*/)?general\.md)#([a-z0-9-]+)")


def slug(heading: str) -> str:
    """Return GitHub's anchor for *heading*."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def split_groups(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Split *text* into its preamble and its `## ` groups, each (heading, body)."""
    parts = re.split(r"(?m)^## (.+)\n", text)
    rest = parts[1:]
    return parts[0], [(rest[i], rest[i + 1]) for i in range(0, len(rest), 2)]


@dataclass(frozen=True)
class Homes:
    """Where each anchor of general.md that moves now lives."""

    file_by_anchor: dict[str, str]
    group_anchor_by_anchor: dict[str, str]

    @classmethod
    def build(cls, moved: list[tuple[str, str]]) -> Homes:
        """Map every group and rule anchor of the *moved* groups to its new file."""
        return cls(
            {
                anchor: MOVES[heading].file
                for heading, body in moved
                for anchor in [
                    slug(heading),
                    *(slug(rule) for rule in re.findall(r"(?m)^### (.+)$", body)),
                ]
            },
            {
                slug(heading): f"#{slug(group)}"
                if (group := MOVES[heading].group)
                else ""
                for heading, _ in moved
            },
        )

    def target(self, anchor: str, from_file: str | None) -> str | None:
        """Return the link to *anchor* from *from_file*, or None if it did not move."""
        file = self.file_by_anchor.get(anchor)
        if file is None:
            return None
        fragment = self.group_anchor_by_anchor.get(anchor, f"#{anchor}")
        return f"{'' if file == from_file else file}{fragment}" or file


def rebase_moved(body: str, own_file: str, homes: Homes) -> str:
    """Rebase the links of text moving from coding/ into *own_file*."""

    def fix(match: re.Match[str]) -> str:
        name, _, anchor = match.group(1).partition("#")
        if name in ("", "general.md") and anchor:
            moved = homes.target(anchor, own_file)
            return f"]({moved or '../coding/general.md#' + anchor})"
        if name in CODING_FILES:
            return f"](../coding/{match.group(1)})"
        return match.group(0)

    return LINK.sub(fix, body)


def write_moved(moved: list[tuple[str, str]], homes: Homes) -> None:
    """Write each new file from the groups that move into it."""
    sections_by_file: dict[str, list[str]] = {}
    for heading, body in moved:
        move = MOVES[heading]
        text = rebase_moved(body, move.file, homes)
        section = (
            f"## {move.group}\n{text}"
            if move.group
            else re.sub(r"(?m)^### ", "## ", text)
        )
        sections_by_file.setdefault(move.file, []).append(section)
    titles = {move.file: move.title for move in MOVES.values()}
    for file, sections in sections_by_file.items():
        body = "".join(sections).rstrip("\n")
        (TARGET_DIR / file).write_text(
            f"# {titles[file]}\n\n<!-- toc -->\n<!-- tocstop -->\n\n{body}\n",
            encoding="utf-8",
        )


def write_general(preamble: str, kept: list[tuple[str, str]], homes: Homes) -> None:
    """Write general.md without the moved groups, its links to them rebased."""

    def fix(match: re.Match[str]) -> str:
        moved = homes.target(match.group(1), None)
        return f"](../cross-cutting-concerns/{moved})" if moved else match.group(0)

    text = preamble + "".join(f"## {heading}\n{body}" for heading, body in kept)
    GENERAL.write_text(
        re.sub(r"\]\(#([a-z0-9-]+)\)", fix, text).rstrip("\n") + "\n",
        encoding="utf-8",
    )


def relink(path: Path, homes: Homes) -> None:
    """Point *path*'s links to a moved anchor of general.md at its new file."""
    in_target = path.parent == TARGET_DIR

    def fix(match: re.Match[str]) -> str:
        moved = homes.target(match.group(2), None)
        if moved is None:
            return match.group(0)
        if in_target:
            return moved
        base = match.group(1).removesuffix("general.md")
        new_base = (
            base.removesuffix("coding/") + "cross-cutting-concerns/"
            if base.endswith("coding/")
            else base + "../cross-cutting-concerns/"
        )
        return new_base + moved

    text = path.read_text(encoding="utf-8")
    new = GENERAL_LINK.sub(fix, text)
    if new != text:
        path.write_text(new, encoding="utf-8")


def main() -> None:
    """Move the groups, then relink every other tracked file."""
    preamble, groups = split_groups(GENERAL.read_text(encoding="utf-8"))
    moved = [(heading, body) for heading, body in groups if heading in MOVES]
    homes = Homes.build(moved)
    TARGET_DIR.mkdir(exist_ok=True)
    write_moved(moved, homes)
    write_general(
        preamble,
        [(heading, body) for heading, body in groups if heading not in MOVES],
        homes,
    )
    written = {TARGET_DIR / move.file for move in MOVES.values()}
    tracked = subprocess.run(
        ["git", "ls-files", "*.md", "*.py", "*.toml", "*.json", "*.sh", "*.yml"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    for path in map(Path, tracked):
        if path not in written and path.parts[0] != "tmp-refactoring":
            relink(path, homes)


if __name__ == "__main__":
    main()
