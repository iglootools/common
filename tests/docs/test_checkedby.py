from pathlib import PurePosixPath

from iglootools.docs.checkedby import Enforcer, regenerate
from iglootools.docs.doclint import Docs
from iglootools.rules import Rule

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
"""


def _regenerated(text: str, enforcers: dict[Rule, list[Enforcer]]) -> str:
    docs = Docs(files={PATH: text}, tracked=frozenset({PATH}), is_common=True)
    return regenerate(docs, enforcers)[PATH]


def _rule(heading: str) -> Rule:
    return Rule(PurePosixPath(PATH), heading)


class TestEnforcer:
    def test_a_check_with_codes_names_them(self) -> None:
        enforcer = Enforcer("lint-setup", ("bare-tool", "tool-pins"))
        assert enforcer.label() == "`lint-setup` (`bare-tool`, `tool-pins`)"

    def test_a_check_without_codes_is_its_task(self) -> None:
        assert Enforcer("lint-ruff").label() == "`lint-ruff`"


class TestRegenerate:
    def test_the_paragraph_follows_the_why(self) -> None:
        text = _regenerated(GUIDELINE, {_rule("Name it"): [Enforcer("lint-ruff")]})
        assert (
            "**Why:** a reader finds it.\n\n**Checked by:** `lint-ruff`.\n\n- A detail."
            in text
        )

    def test_a_stale_paragraph_is_replaced_and_an_unchecked_rule_loses_it(
        self,
    ) -> None:
        checked = _regenerated(
            GUIDELINE,
            {
                _rule("Name it"): [Enforcer("lint-ruff")],
                _rule("Keep it short"): [Enforcer("lint-docs")],
            },
        )
        again = _regenerated(checked, {_rule("Name it"): [Enforcer("lint-types")]})
        assert again == GUIDELINE.replace(
            "**Why:** a reader finds it.\n",
            "**Why:** a reader finds it.\n\n**Checked by:** `lint-types`.\n",
        )

    def test_the_paragraph_is_wrapped_at_80_columns(self) -> None:
        codes = tuple(f"code-number-{n}" for n in range(6))
        text = _regenerated(GUIDELINE, {_rule("Name it"): [Enforcer("lint-x", codes)]})
        lines = text.splitlines()
        start = lines.index(next(line for line in lines if "Checked by" in line))
        assert all(len(line) <= 80 for line in lines[start : start + 3])
        assert lines[start + 1].startswith("`code-number-")

    def test_an_example_in_a_fence_is_left_as_written(self) -> None:
        example = "```markdown\n**Why:** shown.\n\n**Checked by:** `lint-x`.\n```\n"
        guideline = GUIDELINE.replace("- A detail.\n", f"- A detail.\n\n{example}")
        text = _regenerated(guideline, {_rule("Name it"): [Enforcer("lint-ruff")]})
        assert example in text
        assert "**Why:** a reader finds it.\n\n**Checked by:** `lint-ruff`." in text
