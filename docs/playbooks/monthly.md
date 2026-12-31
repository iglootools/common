# Monthly Maintenance

How whoever maintains the iglootools projects finds each month the upgrades
that Renovate will never propose, because a hold, a pin or a version ceiling
stops it, and moves what Claude Code has memorized about each project into the
documents everyone reads. The weekly pass that merges what Renovate does
propose is in [weekly.md](weekly.md).

**Prerequisites:** the workspace synced, as
[weekly.md](weekly.md#bring-the-workspace-up-to-date) does. Every command below
runs from the workspace root.

<!-- toc -->
**On this page**

- [List what is held back](#list-what-is-held-back)
- [Look for majors nobody merged](#look-for-majors-nobody-merged)
- [Retire the trust exemptions](#retire-the-trust-exemptions)
- [Read the deprecation warnings](#read-the-deprecation-warnings)
- [Empty the agents' memories into the guidelines](#empty-the-agents-memories-into-the-guidelines)
- [Check the result](#check-the-result)
<!-- tocstop -->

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
cd <project> && uv run --no-sync iglootools repo pull-requests renovate-dry-run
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

## Empty the agents' memories into the guidelines

Claude Code keeps a memory for each checkout it has worked in, as one file per
fact under `~/.claude/projects/<the checkout's path>/memory/`. A fact kept only
there is invisible to people and to every other agent, and goes stale without
anything failing.

```bash
for d in ~/.claude/projects/*iglootools*/memory; do
  ls "$d"/*.md 2>/dev/null | grep -v '/MEMORY.md$'
done
```

For each memory, in a session opened in its project:

- **Still useful:** move it to where it belongs, then delete it. A rule goes in
  common's guidelines, or the project's `docs/guidelines.md` when only that
  project follows it, as
  [documents/guidelines.md](../../guidelines/documentation/documents/guidelines.md)
  describes. A procedure or a fact about the project goes in its `docs/`. A
  mistake a check or the code could prevent is fixed there instead, by
  autonomous pull requests as
  [workflow.md](../../guidelines/coding/workflow.md#autonomous-merge-when-green-and-report-afterwards)
  describes.
- **Already covered, finished or stale:** delete it.

Delete the memory file, and its line in that directory's `MEMORY.md`, only
once the change that replaces it has merged.

## Check the result

Every hold has a condition that is still unmet, every open major has a plan or
a hold, the latest `preflight` runs carry no deprecation warning, and the
memory listing prints nothing.
