"""
The rules of workflows.md that arbitre has no check for.

Each rule judges the facts arbitre exports (workflowfacts.py) and returns findings
as values, worded by the CLI.

A rule that would not fit a whole family of workflows says so in its own check rather
than asking each project to silence it: a reusable workflow is never dispatched, and a
job whose last step is an action is named after what it delivers, not the task before
it.
"""
