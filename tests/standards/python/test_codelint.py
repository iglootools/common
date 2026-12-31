from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.standards.python.codelint import CodeRule, check_files


def _rules(source: str) -> list[CodeRule]:
    findings = check_files({Path("demo.py"): dedent(source)})
    return [finding.rule for finding in findings]


class TestDataclass:
    def test_a_frozen_data_class_passes(self) -> None:
        assert _rules("@dataclass(frozen=True)\nclass Point:\n    x: int\n") == []

    @pytest.mark.parametrize(
        "decorator",
        ["@dataclass", "@dataclass()", "@dataclasses.dataclass(order=True)"],
    )
    def test_a_mutable_data_class_is_reported(self, decorator: str) -> None:
        assert _rules(f"{decorator}\nclass Point:\n    x: int\n") == [
            CodeRule.FROZEN_DATACLASS,
        ]

    def test_an_exception_is_left_to_be_a_plain_class(self) -> None:
        assert _rules("@dataclass\nclass Failed(ValueError):\n    code: int\n") == []


class TestExit:
    @pytest.mark.parametrize(
        "call",
        ["typer.Exit(1)", "typer.Exit(code=2)", "sys.exit(0)", "SystemExit(1)"],
    )
    def test_zero_one_and_two_pass(self, call: str) -> None:
        assert _rules(f"raise {call}\n") == []

    @pytest.mark.parametrize("call", ["typer.Exit(3)", "sys.exit(code=130)"])
    def test_any_other_code_is_reported(self, call: str) -> None:
        assert _rules(f"raise {call}\n") == [CodeRule.EXIT_CODE]


class TestTimeout:
    @pytest.mark.parametrize(
        "call",
        [
            "urlopen(url)",
            "urllib.request.urlopen(request, data)",
            "socket.create_connection(address)",
            "http.client.HTTPSConnection(host)",
        ],
    )
    def test_a_call_that_can_wait_for_ever_is_reported(self, call: str) -> None:
        assert _rules(f"{call}\n") == [CodeRule.NETWORK_TIMEOUT]

    @pytest.mark.parametrize(
        "call",
        [
            "urlopen(url, timeout=10)",
            "urlopen(url, None, 10)",
            "socket.create_connection(address, 5)",
        ],
    )
    def test_a_bounded_call_passes(self, call: str) -> None:
        assert _rules(f"{call}\n") == []


class TestOptions:
    def test_the_short_forms_pass(self) -> None:
        source = 'typer.Option("--output", "-o")\ntyper.Option("--file", "-f")\n'
        assert _rules(source) == []

    def test_an_option_without_its_short_form_is_reported(self) -> None:
        assert _rules('typer.Option("--output", help="x")\n') == [
            CodeRule.OUTPUT_OPTION,
        ]


class TestIgnoreComments:
    def test_a_comment_above_silences_the_line_under_it(self) -> None:
        source = (
            "# iglootools: ignore=frozen-dataclass it is updated in place\n"
            "@dataclass\nclass Row:\n    x: int\n"
        )
        assert _rules(source) == []

    def test_a_comment_inside_a_string_silences_nothing(self) -> None:
        source = (
            '"""# iglootools: ignore=frozen-dataclass a docstring"""\n'
            "@dataclass\nclass Row:\n    x: int\n"
        )
        assert _rules(source) == [CodeRule.FROZEN_DATACLASS]

    def test_a_comment_without_a_reason_is_reported(self) -> None:
        source = (
            "@dataclass  # iglootools: ignore=frozen-dataclass\n"
            "class Row:\n    x: int\n"
        )
        assert sorted(_rules(source)) == sorted(
            [CodeRule.FROZEN_DATACLASS, CodeRule.INVALID_IGNORE],
        )


def test_a_file_that_does_not_parse_is_reported() -> None:
    assert _rules("def broken(:\n") == [CodeRule.SYNTAX_ERROR]
