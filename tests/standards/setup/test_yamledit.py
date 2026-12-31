from textwrap import dedent

from iglootools.standards.setup.yamledit import (
    add_uv_updates,
    disable_version_updates,
    set_top_level,
)

DEPENDABOT = dedent("""\
    version: 2
    # why
    updates:
      - package-ecosystem: "github-actions"
        directory: "/"
        schedule:
          interval: "weekly"
    """)


def test_uv_goes_first_at_the_other_entries_indent() -> None:
    edited = add_uv_updates(DEPENDABOT)
    assert edited is not None
    assert edited.startswith(
        'version: 2\n# why\nupdates:\n  - package-ecosystem: "uv"\n',
    )
    assert edited.endswith(DEPENDABOT.partition("updates:\n")[2])


def test_a_file_without_updates_is_left_alone() -> None:
    assert add_uv_updates("version: 2\n") is None


def test_a_limit_is_added_after_the_entry_s_last_key() -> None:
    text = DEPENDABOT + "\n  # the next one\n"
    assert disable_version_updates(text) == (
        DEPENDABOT + "    open-pull-requests-limit: 0\n\n  # the next one\n"
    )


def test_a_limit_that_lets_updates_through_becomes_0_with_its_comment() -> None:
    text = DEPENDABOT + "    open-pull-requests-limit: 5 # some\n"
    assert disable_version_updates(text) == text.replace("5 # some", "0 # some")


def test_a_top_level_key_is_replaced_or_added() -> None:
    text = "overrides:\n  a: 1\nage: 10 # low\n"
    assert set_top_level(text, "age", "20") == text.replace("10", "20")
    assert set_top_level("a: 1\n", "age", "20") == "a: 1\n\nage: 20\n"
    assert set_top_level("", "age", "20") == "age: 20\n"
