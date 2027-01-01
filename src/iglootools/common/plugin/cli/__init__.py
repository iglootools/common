"""The `iglootools common plugin` commands: hooks, skills and agents."""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.common.plugin.cli import (
    project_hooks_cmd as project_hooks_cmd,
    project_skills_cmd as project_skills_cmd,
)
from iglootools.common.plugin.cli.app import app

__all__ = ["app"]
