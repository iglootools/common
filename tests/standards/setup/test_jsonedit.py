from textwrap import dedent

import pytest

from iglootools.standards.setup.jsonedit import (
    add_item,
    remove_item,
    replace_item,
    set_value,
)

DOCUMENT = dedent("""\
    {
      // what this file is
      "url": "https://example.org", // not a comment: the string
      "nested": { "a": 1 },
      "list": [
        // the first
        "one",
        "two" // the second
      ],
      "last": true // stays with last
    }
    """)


class TestSetValue:
    def test_a_value_changes_where_it_stands(self) -> None:
        assert set_value(DOCUMENT, ("nested", "a"), 2) == (
            DOCUMENT.replace('"a": 1', '"a": 2')
        )

    def test_a_new_key_goes_last_and_leaves_the_comments_in_place(self) -> None:
        assert set_value(DOCUMENT, ("new",), value=False) == DOCUMENT.replace(
            '"last": true // stays with last\n',
            '"last": true, // stays with last\n  "new": false\n',
        )

    def test_a_new_key_joins_an_inline_object(self) -> None:
        assert set_value(DOCUMENT, ("nested", "b"), "x") == (
            DOCUMENT.replace('{ "a": 1 }', '{ "a": 1, "b": "x" }')
        )

    def test_missing_objects_are_made(self) -> None:
        edited = set_value("{}\n", ("a", "b"), 1)
        assert edited == '{ "a": { "b": 1 } }\n'

    def test_a_trailing_comma_is_kept(self) -> None:
        assert set_value('{\n  "a": 1,\n}\n', ("b",), 2) == (
            '{\n  "a": 1,\n  "b": 2,\n}\n'
        )

    @pytest.mark.parametrize("text", ["", "[]", "{", '{"a": 1}'])
    def test_what_cannot_be_done_safely_is_refused(self, text: str) -> None:
        assert set_value(text, ("a", "b"), 2) is None


class TestItems:
    def test_an_item_joins_the_list(self) -> None:
        assert add_item(DOCUMENT, ("list",), "three") == DOCUMENT.replace(
            '"two" // the second\n',
            '"two", // the second\n    "three"\n',
        )

    def test_a_missing_or_empty_list_gets_the_item(self) -> None:
        assert add_item("{}", ("a",), "x") == '{ "a": ["x"] }'
        assert add_item('{ "a": [] }', ("a",), "x") == '{ "a": ["x"] }'

    def test_an_item_is_replaced_in_place(self) -> None:
        assert replace_item(DOCUMENT, ("list",), "two", "2") == (
            DOCUMENT.replace('"two"', '"2"')
        )

    def test_an_item_goes_with_its_line(self) -> None:
        assert remove_item(DOCUMENT, ("list",), "one") == (
            DOCUMENT.replace('    "one",\n', "")
        )

    def test_the_last_item_of_strict_json_goes(self) -> None:
        text = '{\n  "a": [\n    "x",\n    "y"\n  ]\n}\n'
        edited = remove_item(text, ("a",), "y")
        assert edited is not None
        assert '"y"' not in edited

    def test_an_item_the_list_lacks_changes_nothing(self) -> None:
        assert replace_item(DOCUMENT, ("list",), "four", "4") is None
        assert remove_item(DOCUMENT, ("list",), "four") is None
