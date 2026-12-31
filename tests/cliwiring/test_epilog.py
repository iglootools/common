from iglootools.cliwiring.epilog import parse_rules_epilog, rules_epilog
from iglootools.foundation import rules


class TestRulesEpilog:
    def test_the_rules_read_back_as_given_brackets_included(self) -> None:
        cited = (rules.SETTINGS, rules.LINT_SETUP)
        assert parse_rules_epilog(rules_epilog(*cited)) == cited

    def test_an_epilog_without_the_header_names_no_rule(self) -> None:
        assert parse_rules_epilog("See also the README.") == ()
