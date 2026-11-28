# Monthly Maintenance

How whoever maintains the iglootools projects finds each month the upgrades
that Renovate will never propose, because a hold, a pin or a version ceiling
stops it. The weekly pass that merges what Renovate does propose is in
[weekly.md](weekly.md).

**Prerequisites:** the workspace synced, as
[weekly.md](weekly.md#bring-the-workspace-up-to-date) does. Every command below
runs from the workspace root.

## List what is held back

```bash
grep -n '"allowedVersions"\|"enabled": false\|"ignoreDeps"' */renovate.json
grep -n 'requires-python' */pyproject.toml
grep -n '"~' */package.json
```

Each hold names in its `description` the condition that lifts it, and often
the command that checks it. alberta-hiking-resources' TypeScript hold gives
`npm view typescript-eslint peerDependencies`. Run each one. When the
condition is met, lift the hold on a branch of its own, and widen the range
it guarded in the same commit.

A ceiling with no hold behind it is a finding too: one project pinned below a
Python version every other project allows (photree's `<3.15`, today) is either
held for a reason its `renovate.json` should state, or late.

## Look for majors nobody merged

Open each project's Dependency Dashboard issue. A major update left open for a
month, or listed as awaiting approval, needs a decision: plan the migration,
or add a hold that says why and what lifts it.

To see what Renovate would propose from a checkout, without waiting for it:

```bash
cd <project> && mise run renovate-dry-run
```

## Retire the trust exemptions

common's [mise.toml](../../mise.toml) exempts single package versions from
mise's trust check (`trust_policy_excludes`), each with the condition that
retires it. Check the condition and drop the exemption once it is met, as
[dependency-automation.md](../../guidelines/project-setup/dependency-automation.md#validate-and-preview-the-config-with-renovate-itself)
describes.

## Read the deprecation warnings

Open the latest `preflight` run on `main` in each project and read its
annotations. GitHub Actions warns there months ahead of removing a runner
image or a Node runtime, and nothing else surfaces it.

## Check the result

Every hold has a condition that is still unmet, every open major has a plan or
a hold, and the latest `preflight` runs carry no deprecation warning.
