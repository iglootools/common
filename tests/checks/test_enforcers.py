from iglootools import rules
from iglootools.checks.enforcers import enforcers
from iglootools.docs.checkedby import Enforcer


def test_a_lint_and_a_generator_s_lint_name_their_rule() -> None:
    found = enforcers()
    assert found[rules.DEAD_CODE] == [Enforcer("lint-dead-code")]
    assert found[rules.SETTINGS] == [Enforcer("lint-settings-table")]


def test_the_checks_of_a_rule_come_in_the_order_of_their_tasks() -> None:
    assert [enforcer.label() for enforcer in enforcers()[rules.TY]] == [
        "`lint-setup` (`ty-config`)",
        "`lint-types`",
    ]


def test_a_rule_level_check_names_its_codes_once() -> None:
    lint_commits = [
        enforcer
        for enforcer in enforcers()[rules.LINT_COMMITS]
        if enforcer.task == "lint-commits"
    ]
    assert len(lint_commits) == 1


def test_neither_a_formatter_nor_a_test_suite_is_an_enforcer() -> None:
    tasks = {enforcer.task for found in enforcers().values() for enforcer in found}
    assert not {task for task in tasks if not task.startswith("lint-")}
