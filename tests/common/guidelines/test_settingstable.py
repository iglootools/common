from pathlib import PurePosixPath

from iglootools.common.guidelines import settingstable
from iglootools.foundation.rules import Rule
from iglootools.projectfacts.declared import Setting, SettingType


class TestFormatTable:
    def test_rows_keep_their_order_between_the_markers(self) -> None:
        rule = Rule(PurePosixPath("guidelines/project-setup/mise.md"), "Run it")
        table = settingstable.format_table(
            [
                Setting("tasks.lint", SettingType.STRINGS, "none", "Own lints.", rule),
                Setting("package", SettingType.STRING, "`x`", "The package.", rule),
            ],
        )
        lines = table.splitlines()
        assert lines[0] == settingstable.BEGIN_MARKER
        assert lines[-1] == settingstable.END_MARKER
        assert lines[4:6] == [
            (
                "| `tasks.lint` | list of strings | none | Own lints. "
                "| [Run it](mise.md#run-it) |"
            ),
            "| `package` | string | `x` | The package. | [Run it](mise.md#run-it) |",
        ]
