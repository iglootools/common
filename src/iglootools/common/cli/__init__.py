"""The `iglootools common` commands: maintain iglootools/common."""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.common.cli import (
    release_cmd as release_cmd,
    check_indexes_cmd as check_indexes_cmd,
    checked_by_cmd as checked_by_cmd,
    project_hooks_cmd as project_hooks_cmd,
    project_skills_cmd as project_skills_cmd,
    usage_table_cmd as usage_table_cmd,
    settings_table_cmd as settings_table_cmd,
    rule_tables_cmd as rule_tables_cmd,
)
from iglootools.common.cli.app import app

__all__ = ["app"]
