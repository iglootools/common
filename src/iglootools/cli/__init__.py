"""
The `iglootools` command: its root, and the scopes made of several domains'.

A command is a plain function in its domain's `cli`. The scope's module here
registers it, with its name, its place in `--help` and the rules it cites.
"""

from iglootools.cli.root import app, main

__all__ = ["app", "main"]
