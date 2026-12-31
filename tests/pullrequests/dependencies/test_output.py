from iglootools.pullrequests.dependencies import output as dependencies_output
from iglootools.pullrequests.dependencies.lookup import ProposedUpdate
from iglootools.pullrequests.dependencies.updates import Update


class TestFormatUpdates:
    UPDATES = tuple(Update(f"package{n}", "1.0", "2.0", "minor") for n in range(6))

    def test_updates_within_the_limit_take_a_line_each(self) -> None:
        assert dependencies_output.format_updates(self.UPDATES[:5], limit=5) == [
            f"package{n} 1.0 → 2.0 (minor)" for n in range(5)
        ]

    def test_updates_past_the_limit_end_with_how_many_are_left_out(self) -> None:
        assert dependencies_output.format_updates(self.UPDATES, limit=5) == [
            *(f"package{n} 1.0 → 2.0 (minor)" for n in range(4)),
            "… and 2 more",
        ]

    def test_an_update_without_a_size_leaves_it_out(self) -> None:
        assert dependencies_output.format_update(Update("tar", "7.5.23", "7.5.24")) == (
            "tar 7.5.23 → 7.5.24"
        )


class TestFormatProposed:
    def test_the_columns_line_up(self) -> None:
        updates = (
            ProposedUpdate("mise", "mise.toml", "uv", "0.13", ("0.14", "1.0")),
            ProposedUpdate("pep621", "pyproject.toml", "typer", "0.29.5", ("0.30",)),
        )
        assert dependencies_output.format_proposed(updates).splitlines() == [
            "mise    mise.toml       uv     0.13    0.14, 1.0",
            "pep621  pyproject.toml  typer  0.29.5  0.30",
        ]

    def test_no_update_says_so(self) -> None:
        assert dependencies_output.format_proposed(()) == "No updates."
