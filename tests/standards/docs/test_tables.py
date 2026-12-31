from iglootools.standards.docs.tables import render_table


def test_each_row_is_a_line_under_the_header() -> None:
    assert render_table(["Key", "Type"], [["`a`", "string"], ["`b`", ""]]) == (
        "| Key | Type |\n|---|---|\n| `a` | string |\n| `b` |  |"
    )


def test_a_bare_pipe_is_escaped_once() -> None:
    row = render_table(["Key"], [[r"`a | b` or c \| d"]]).splitlines()[-1]
    assert row == r"| `a \| b` or c \| d |"
