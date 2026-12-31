"""
Bring the Claude Code plugins each project enables up to date, at project scope.

A project commits which plugins it enables, in `.claude/settings.json`, but whether
one is installed, and which version, is recorded only on the machine. Each marketplace
the plugins come from is added where the machine lacks it, from where a project declares
it under `extraKnownMarketplaces`, and refreshed otherwise; then each enabled plugin is
updated where it is installed for the project and installed where it is not. A session
in any project then loads what the project asks for, at the newest version its
marketplace serves, once Claude Code is restarted or its plugins reloaded there.
"""
