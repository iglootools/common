# Continuous Integration

What a project's `docs/continuous-integration.md` holds besides its workflows:
the GitHub settings recorded as commands. Read it before changing a setting that
lives outside the repository's files, or recording one. Listing every workflow
there is
[workflows.md › List every workflow in `docs/continuous-integration.md`](../../project-setup/workflows.md#list-every-workflow-in-docscontinuous-integrationmd)'s
rule.

## Record repository settings as commands in one place

Record each setting that lives outside the repository's files, such as
rulesets, Dependabot alerts and security updates, Actions secrets, the Pages
source and the dependency graph, in the `## GitHub Config` section of
`docs/continuous-integration.md` (`CONTRIBUTING.md` in a repository with no
`docs/`).

**Why:** none of these settings live in a file, so none are reviewed, and a
repository recreated from its contents comes back without them.

- One section, beside the workflows, although some settings are not CI's, such
  as Dependabot alerts or private vulnerability reporting: most exist for a
  workflow to run or decide what its results gate, and recreating a repository
  is then one checklist.
- Setting up Renovate's access to the repository, where it needs any, goes
  there too.

Record each one as:

- the command that applies it (`gh api --method POST …`), so it can be
  re-applied rather than reconstructed from the UI;
- the command that verifies it, with the expected output — several of these
  settings report success while doing nothing (an `active` ruleset with an empty
  `include` list, a `PUT` that returns `204` and prints nothing);
- one sentence of why, where the setting is not self-explanatory.

The publishing *target* — a PyPI trusted publisher and the GitHub environments
it names — is release configuration, in `docs/releasing-and-publishing.md`,
linked from that section. What the rulesets contain, and what to do when a plan
cannot have them, is in
[repository.md](../../project-setup/repository.md#protect-the-default-branch-and-release-tags).
