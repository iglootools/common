from pathlib import PurePosixPath
from typing import Annotated

import pytest
import typer

from iglootools.common.cli import command_rows
from iglootools.docs import usage
from iglootools.rules import Rule


def _app() -> typer.Typer:
    app = typer.Typer()
    github = typer.Typer()
    app.add_typer(github, name="github")

    @github.command(
        "merge-when-green",
        help="Merge a pull request once every check has passed,\nthen delete its "
        "branch.\n\nDetail the table leaves out.",
    )
    def merge(pr: int) -> None:
        pass

    @github.command("adopt")
    def adopt(
        version: Annotated[str | None, typer.Argument()] = None,
    ) -> None:
        """Adopt a release."""

    @github.command("secret", hidden=True)
    def secret() -> None:
        """Never listed."""

    @app.command("preflight")
    def preflight() -> None:
        """Check everything."""

    return app


class TestCommandRows:
    def test_every_visible_command_is_a_row_with_its_arguments(self) -> None:
        rows = command_rows(typer.main.get_command(_app()))
        assert sorted(rows, key=lambda row: row.words) == [
            usage.CommandRow(("github", "adopt", "[<version>]"), "Adopt a release."),
            usage.CommandRow(
                ("github", "merge-when-green", "<pr>"),
                "Merge a pull request once every check has passed, then delete its "
                "branch.",
            ),
            usage.CommandRow(("preflight",), "Check everything."),
        ]

    def test_anything_typer_did_not_build_is_refused(self) -> None:
        with pytest.raises(TypeError):
            command_rows(object())


class TestFormatTable:
    def test_rows_are_sorted_between_the_markers(self) -> None:
        table = usage.format_table(
            [
                usage.CommandRow(("workspace", "sync"), "Sync."),
                usage.CommandRow(("docs", "toc"), "Tables of contents."),
            ],
        )
        lines = table.splitlines()
        assert lines[0] == usage.BEGIN_MARKER
        assert lines[-1] == usage.END_MARKER
        assert lines[4:6] == [
            "| `iglootools docs toc` | Tables of contents. |",
            "| `iglootools workspace sync` | Sync. |",
        ]

    def test_markdown_in_a_summary_is_escaped_but_not_in_a_code_span(self) -> None:
        table = usage.format_table(
            [
                usage.CommandRow(
                    ("x",),
                    "Print <last> for lint-*, test-*, as `a|b*` says.",
                ),
            ],
        )
        assert r"Print \<last\> for lint-\*, test-\*, as `a|b*` says." in table


class TestSplice:
    def test_the_table_replaces_what_was_between_the_markers(self) -> None:
        document = f"Intro\n\n{usage.BEGIN_MARKER}\nold\n{usage.END_MARKER}\n\nOutro\n"
        assert usage.splice(document, "NEW") == "Intro\n\nNEW\n\nOutro\n"

    @pytest.mark.parametrize(
        "document",
        ["no markers", usage.END_MARKER + "\n" + usage.BEGIN_MARKER],
    )
    def test_missing_or_misordered_markers_are_an_error(self, document: str) -> None:
        with pytest.raises(usage.UsageTableError) as raised:
            usage.splice(document, "NEW")
        assert raised.value.kind == usage.UsageTableErrorKind.MARKERS_MISSING


def test_the_summary_is_the_first_paragraph_on_one_line() -> None:
    assert usage.summary_of("  First line\n  continued.\n\n  More.\n") == (
        "First line continued."
    )


class TestFormatRuleLink:
    def test_a_link_is_relative_to_the_document_it_sits_in(self) -> None:
        rule = Rule(
            PurePosixPath("guidelines/coding/git.md"),
            "Type a change users read as `feat:`, never `docs:`",
        )
        assert usage.format_rule_link(
            rule,
            PurePosixPath("guidelines/project-setup/iglootools-cli.md"),
        ) == (
            "[Type a change users read as `feat:`, never `docs:`]"
            "(../coding/git.md#type-a-change-users-read-as-feat-never-docs)"
        )
