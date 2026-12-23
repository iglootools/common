# Continuous Integration

What a project's `docs/continuous-integration.md` holds besides its workflows:
the GitHub settings, as the command that applies the shared ones and the
commands that apply the project's own. Read it before changing a setting that
lives outside the repository's files, or recording one. Listing every workflow
there is
[workflows.md › List every workflow in `docs/continuous-integration.md`](../../project-setup/workflows.md#list-every-workflow-in-docscontinuous-integrationmd)'s
rule.

## Record repository settings as commands in one place

Record every setting that lives outside the repository's files in the
`## GitHub Config` section of `docs/continuous-integration.md`
(`CONTRIBUTING.md` in a repository with no `docs/`). Open it with the command
that applies the settings every repository shares, then record each of the
project's own settings, such as an Actions secret, the Pages source or a
deployment environment, as commands:

```markdown
## GitHub Config

The settings every iglootools repository shares, explained in
[repository.md](https://github.com/iglootools/common/blob/main/guidelines/project-setup/repository.md#apply-the-shared-github-settings-with-iglootools):

    uv run --no-sync iglootools repo github-settings -n   # what differs
    uv run --no-sync iglootools repo github-settings      # set it
```

**Why:** none of these settings live in a file, so none are reviewed, and a
repository recreated from its contents comes back without them. The shared
ones are defined once, in the command, so a project's copy of them could only
drift.

**Not checked:** the settings live in GitHub, outside the repository's files, so
no check can tell whether the section lists them all.

- One section, beside the workflows, although some settings are not CI's, such
  as Dependabot alerts or private vulnerability reporting: most exist for a
  workflow to run or decide what its results gate, and recreating a repository
  is then one checklist.
- Setting up Renovate's access to the repository, where it needs any, goes
  there too.
- A shared setting the project needs differently is not recorded here: the
  command learns the difference, as
  [iglootools-cli.md](../../project-setup/iglootools-cli.md#teach-iglootools-a-projects-difference-instead-of-working-around-it)
  describes.

Record each of the project's own settings as:

- the command that applies it (`gh api --method POST …`), so it can be
  re-applied rather than reconstructed from the UI;
- the command that verifies it, with the expected output — several of these
  settings report success while doing nothing (an `active` ruleset with an empty
  `include` list, a `PUT` that returns `204` and prints nothing);
- one sentence of why, where the setting is not self-explanatory.

The publishing *target* — a PyPI trusted publisher and the GitHub environments
it names — is release configuration, in `docs/releasing-and-publishing.md`,
linked from that section.
