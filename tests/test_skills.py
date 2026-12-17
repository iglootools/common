"""
Every audit skill runs only when the user types it.

An audit starts several agents and takes a while, so Claude must never start one by
itself: each skill sets `disable-model-invocation: true` (docs/usage.md).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(
    [*ROOT.glob("skills/*/SKILL.md"), *ROOT.glob(".claude/skills/*/SKILL.md")],
)
FRONT_MATTER = re.compile(r"\A---\n(?P<body>.*?)\n---\n", re.DOTALL)


def _front_matter(path: Path) -> str:
    match = FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    if match is None:
        pytest.fail(f"{path.relative_to(ROOT)} has no front matter")
    return str(match["body"])


def test_there_are_skills_to_check() -> None:
    assert SKILLS


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_runs_only_when_typed(path: Path) -> None:
    assert "disable-model-invocation: true" in _front_matter(path).splitlines()
