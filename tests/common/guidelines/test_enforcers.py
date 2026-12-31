from iglootools.common.guidelines.enforcers import enforcers
from iglootools.foundation import rules


def test_a_lint_and_a_generator_s_lint_name_their_rule() -> None:
    found = enforcers()
    assert found[rules.DEAD_CODE] == ["lint-dead-code"]
    assert found[rules.SETTINGS] == ["lint-settings-table"]


def test_the_checks_of_a_rule_come_in_the_order_of_their_tasks() -> None:
    assert enforcers()[rules.TY] == ["lint-setup", "lint-types"]


def test_neither_a_formatter_nor_a_test_suite_is_an_enforcer() -> None:
    tasks = {task for found in enforcers().values() for task in found}
    assert not {task for task in tasks if not task.startswith("lint-")}
