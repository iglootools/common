"""
The rules of the project-setup guidelines that a project's own files show broken.

Each rule reads the files git tracks at a project's root (`mise.toml`, the file tasks
under `mise-tasks/`, `pyproject.toml`, `.gitignore`, `renovate.json` and
`.claude/settings.json`) and returns findings as values, worded by the CLI. The rules
about workflows are in iglootools.standards.githubworkflows.workflowrules, and arbitre
checks the rest of a workflow.

What differs between projects is read from the project, never configured: a Python
project is one whose `pyproject.toml` has a `[build-system]`, or a uv workspace, whose
members are packages; only the first can publish one; common is the one whose package
is `iglootools`.

One module per subject. `iglootools.standards.setup.check` runs them all.
"""
