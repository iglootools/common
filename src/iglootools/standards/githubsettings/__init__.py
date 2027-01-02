"""
The GitHub settings every iglootools repository shares: read, compared and applied.

These settings live outside the repository's files, so nothing reviews them, and a
repository recreated from its contents comes back without them. This package is their
one definition: guidelines/project-setup/repository.md and dependency-automation.md say
what each is for, and `iglootools repo github-settings apply` and `workspace
github-settings apply` apply them. What differs between repositories is read from the
repository itself rather than configured: whether it is private, the jobs its preflight
workflow has, whether it regenerates mise.lock, and the release tag prefixes its
pyproject.toml declares.

Reading decides, for each setting, the requests that would bring it in line; applying
sends them. A setting GitHub cannot have here, such as a ruleset on a private repository
on the free plan, is unavailable rather than wrong. Settings that hold a secret, the
visibility of the images a repository publishes, and the organization's apps, are only
checked: they are set up by hand, once.
"""
