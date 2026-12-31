"""
Cut a release of iglootools/common, as docs/releasing-and-publishing.md describes.

The version bump goes through a pull request merged once green, like any change. Only
then are the two tags made, on the merge commit: `iglootools--v<version>`, which `claude
plugin tag` creates and the plugin installs by, and the plain `v<version>`, which
projects pin the workflows, presets and command by. Both must name the same commit, and
the release checks that they do.

Both the bump and the tags are made in temporary worktrees started from origin's
default branch, so the checkout the release runs from is never switched: it works while
another worktree holds the default branch, or someone works in the checkout.
"""
