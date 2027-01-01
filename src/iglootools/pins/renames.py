"""
The iglootools commands a release renamed, and rewriting their old names in a project.

A project calls iglootools commands by name, in its documents and settings, and runs the
release it pins, so once it adopts a release that renamed one, the old name fails its
own checks. Adopting therefore rewrites each old name to the new in the project's
tracked files, in the commit that moves the pins, and the pull request passes and
merges.

A rename stays listed while a project may still pin a release from before it.
"""

import re
from collections.abc import Mapping
from pathlib import Path

from iglootools.commonpins.references import SKIPPED
from iglootools.foundation.process import Run, capture

type Renames = tuple[tuple[re.Pattern[str], str], ...]
"""What finds each old name in a text, and the name it has now."""


def patterns(
    new_names: Mapping[str, str],
    now_groups: Mapping[str, str],
) -> Renames:
    """
    Return what finds each old name of *new_names* in a text, and its new name.

    *now_groups* gives the old names that are groups now, with their commands
    (`list|lint`). Adopting runs at every release, so a name already new has to stay as
    it is.
    """
    # Whole names only: `common adopt` must not match inside `common adopt-all`, nor
    # `build` inside `python build`.
    return tuple(
        (
            re.compile(
                rf"\biglootools {old}(?![\w-])"
                + (rf"(?! (?:{now_groups[old]})\b)" if old in now_groups else ""),
            ),
            f"iglootools {new}",
        )
        for old, new in new_names.items()
    )


RENAMED = patterns({}, {})
"""
What finds each renamed command, and its new name: none since 8.0.0.

Each key of the first table is an old name, without the `iglootools` before it.
"""


def rename(text: str, renamed: Renames = RENAMED) -> tuple[str, int]:
    """Return *text* with every renamed command's old name replaced, and how many."""
    count = 0
    for pattern, new in renamed:
        text, found = pattern.subn(new, text)
        count += found
    return text, count


def candidate_files(root: Path, *, run: Run = capture) -> list[Path]:
    """List the tracked files under *root* naming an iglootools command, locks aside."""
    names = run(["git", "ls-files", "-z"], root).stdout.split("\0")
    return [
        root / name
        for name in names
        if name and not name.startswith(SKIPPED) and _names_a_command(root / name)
    ]


def _names_a_command(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError, OSError:
        return False
    return "iglootools " in text
