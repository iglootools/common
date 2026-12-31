import tomllib
from textwrap import dedent

import pytest

from iglootools.standards.setup.tomledit import add_item, set_value

DOCUMENT = dedent("""\
    [settings]
    # why the lock
    lockfile = false # keep me
    python.uv_venv_auto = "create"

    # what the environment is for
    [env]
    A = "1"

    [lint]
    ignore = [
      # the reason
      "D203",
    ]

    # BEGIN GENERATED
    [tasks.lint]
    run = "lint"
    # END GENERATED
    """)


class TestSetValue:
    def test_a_value_changes_where_it_stands_with_its_comments(self) -> None:
        assert set_value(DOCUMENT, ("settings", "lockfile"), value=True) == (
            DOCUMENT.replace("lockfile = false", "lockfile = true")
        )

    def test_a_dotted_key_keeps_its_form(self) -> None:
        keys = ("settings", "python", "uv_venv_auto")
        assert set_value(DOCUMENT, keys, "source") == (
            DOCUMENT.replace('"create"', '"source"')
        )

    def test_a_new_key_goes_under_its_header_not_the_next_table_s_comment(self) -> None:
        assert set_value(DOCUMENT, ("settings", "age"), "14d") == (
            DOCUMENT.replace("[settings]\n", '[settings]\nage = "14d"\n')
        )

    def test_a_new_table_goes_above_the_generated_part(self) -> None:
        edited = set_value(
            DOCUMENT,
            ("hooks", "postinstall"),
            "x",
            before="# BEGIN GENERATED",
        )
        assert edited == DOCUMENT.replace(
            "# BEGIN GENERATED",
            '[hooks]\npostinstall = "x"\n\n# BEGIN GENERATED',
        )

    def test_a_new_table_follows_those_it_belongs_with(self) -> None:
        edited = set_value(DOCUMENT, ("settings", "npm", "auto"), value=True)
        assert edited == DOCUMENT.replace(
            "# what the environment is for",
            "[settings.npm]\nauto = true\n\n# what the environment is for",
        )

    def test_an_empty_document_gets_the_table(self) -> None:
        assert set_value("", ("a", "b"), 1) == "[a]\nb = 1\n"

    def test_a_table_is_written_inline(self) -> None:
        edited = set_value(DOCUMENT, ("env", "B"), {"value": "x", "tools": True})
        assert edited is not None
        assert 'B = { value = "x", tools = true }\n' in edited

    @pytest.mark.parametrize(
        ("text", "keys"),
        [
            ("not toml", ("a", "b")),
            ("a = 1\n", ("a", "b")),
        ],
    )
    def test_what_cannot_be_done_safely_is_refused(
        self,
        text: str,
        keys: tuple[str, ...],
    ) -> None:
        assert set_value(text, keys, 2) is None

    def test_a_header_inside_a_string_is_not_taken_for_a_table(self) -> None:
        text = 'doc = """\n[settings]\n"""\n'
        edited = set_value(text, ("settings", "a"), 1)
        assert edited is not None
        assert tomllib.loads(edited) == {**tomllib.loads(text), "settings": {"a": 1}}


class TestAddItem:
    def test_an_item_joins_the_list_with_its_comments_kept(self) -> None:
        assert add_item(DOCUMENT, ("lint", "ignore"), "D212") == (
            DOCUMENT.replace('  "D203",\n', '  "D203",\n  "D212",\n')
        )

    def test_a_missing_list_is_made(self) -> None:
        edited = add_item(DOCUMENT, ("lint", "select"), "ALL")
        assert edited is not None
        assert '[lint]\nselect = ["ALL"]\n' in edited

    def test_a_value_that_is_no_list_is_left_alone(self) -> None:
        assert add_item(DOCUMENT, ("settings", "lockfile"), "x") is None
