"""The `iglootools repo docs` commands: references, TOCs, the docs lint."""

# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from iglootools.standards.docs.cli import (
    toc_cmd as toc_cmd,
    depgraph_cmd as depgraph_cmd,
    cli_reference_cmd as cli_reference_cmd,
    tasks_cmd as tasks_cmd,
    lint_cmd as lint_cmd,
)
from iglootools.standards.docs.cli.app import app

__all__ = ["app"]
