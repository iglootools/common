"""
Every check a project can run, by family, and which apply to a given project.

A check is declared once here: its family, its name, what it needs, and how it runs.
Which apply follows from the project's files (a package, a lock file, a package.json
script) and its `[tool.iglootools]` settings, so the same names run the same checks in
every project, and a project lists only what is its own: test suites, and its own mise
tasks per family (mise.md › Run the checks through iglootools).
"""
