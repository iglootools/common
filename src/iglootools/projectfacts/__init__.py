"""
The project a command works on, and what the checks run, read from its pyproject.toml.

Every `[tool.iglootools]` key is listed in iglootools.projectfacts.declared, which the
settings table in guidelines/project-setup/iglootools-cli.md is generated from; a key it
does not list is refused. Every default fits nbkp and photree, so a project writes only
the keys it needs to change. metadata.load_project reads what needs a [project] table,
and settings.load_settings what the checks run, which a project that builds no package
has too.
"""
