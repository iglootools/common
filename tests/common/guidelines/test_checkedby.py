from pathlib import PurePosixPath

from iglootools.common.guidelines.checkedby import regenerate
from iglootools.foundation.rules import Rule
from iglootools.standards.docs.doclint.model import Docs

PATH = "guidelines/coding/demo.md"
GUIDELINE = """\
# Demo

## Rules

### Name it

Name it.

**Why:** a reader finds it.

- A detail.

### Group

#### Keep it short

Keep it short.

**Why:** it is read often.

**Not checked:** judgement.
"""


def _regenerated(text: str, enforcers: dict[Rule, list[str]]) -> str:
    docs = Docs(files={PATH: text}, tracked=frozenset({PATH}), is_common=True)
    return regenerate(docs, enforcers)[PATH]


def _rule(heading: str) -> Rule:
    return Rule(PurePosixPath(PATH), heading)


class TestRegenerate:
    def test_the_line_follows_the_why(self) -> None:
        text = _regenerated(GUIDELINE, {_rule("Name it"): ["lint-ruff", "lint-x"]})
        assert (
            "**Why:** a reader finds it.\n\n"
            "**Checked by:** `lint-ruff`, `lint-x`.\n\n- A detail."
        ) in text

    def test_the_kind_written_by_hand_is_kept_on_the_same_line(self) -> None:
        text = _regenerated(GUIDELINE, {_rule("Keep it short"): ["lint-docs"]})
        assert (
            "**Why:** it is read often.\n\n"
            "**Checked by:** `lint-docs`. **Not checked:** judgement.\n"
        ) in text

    def test_a_check_that_no_longer_holds_the_rule_leaves_the_kind(self) -> None:
        checked = _regenerated(GUIDELINE, {_rule("Keep it short"): ["lint-docs"]})
        assert _regenerated(checked, {}) == GUIDELINE

    def test_two_paragraphs_become_one_line(self) -> None:
        split = GUIDELINE.replace(
            "**Why:** a reader finds it.\n",
            "**Why:** a reader finds it.\n\n**Checked by:** `lint-x`.\n\n"
            "**Not checked:** process.\n",
        )
        text = _regenerated(split, {_rule("Name it"): ["lint-x"]})
        assert "**Checked by:** `lint-x`. **Not checked:** process.\n\n- A" in text

    def test_an_example_in_a_fence_is_left_as_written(self) -> None:
        example = "```markdown\n**Why:** shown.\n\n**Checked by:** `lint-x`.\n```\n"
        guideline = GUIDELINE.replace("- A detail.\n", f"- A detail.\n\n{example}")
        text = _regenerated(guideline, {_rule("Name it"): ["lint-ruff"]})
        assert example in text
        assert "**Why:** a reader finds it.\n\n**Checked by:** `lint-ruff`." in text
