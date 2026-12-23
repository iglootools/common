# pnpm Guidelines

How a project that installs JavaScript packages with pnpm configures it:
`pnpm-workspace.yaml` and `pnpm-lock.yaml`. Read it before changing either, or
before adding, upgrading or removing a JavaScript package.

## Hold pnpm's resolution 14 days with `minimumReleaseAge`

```yaml
# 14 days, in minutes
minimumReleaseAge: 20160
```

**Why:** `pnpm add`, `pnpm update` and a lock refresh otherwise take a release
published a minute ago. Renovate holds only the packages it bumps: the
transitive packages pnpm resolves while re-locking are as young as the registry
serves. This setting holds both, as
[security.md › Hold every update](../cross-cutting-concerns/security.md#hold-every-update-until-its-release-is-14-days-old)
asks.

**Checked by:** `lint-setup` (`release-age`).

- It goes in `pnpm-workspace.yaml`, which pnpm reads its settings from, not
  `.npmrc`.
- **pnpm checks the lock against it too**, at every install: a package locked
  before the setting, or by a pnpm without it, fails `pnpm install` until the
  lock is resolved again (`pnpm clean --lockfile`, then `pnpm install`).
- **Take one release early** by listing it in `minimumReleaseAgeExclude`, as
  `<name>@<version>`, with a comment naming the reason and the date it turns
  14 days old, then remove it on that date.
- **A security update from Dependabot** for a release younger than 14 days
  fails to lock: add the exception on its branch, as above.
- `iglootools repo lint-setup` checks the setting where `pnpm-lock.yaml` is
  tracked (`release-age`).
