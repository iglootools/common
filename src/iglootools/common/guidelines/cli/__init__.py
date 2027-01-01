"""The `iglootools common guidelines` commands: indexes and generated tables."""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.common.guidelines.cli import (
    check_indexes_cmd as check_indexes_cmd,
    checked_by_cmd as checked_by_cmd,
    usage_table_cmd as usage_table_cmd,
    settings_table_cmd as settings_table_cmd,
    rule_tables_cmd as rule_tables_cmd,
)
from iglootools.common.guidelines.cli.app import app

__all__ = ["app"]
