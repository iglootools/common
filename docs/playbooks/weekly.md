# Weekly Maintenance

How whoever maintains the iglootools projects keeps them current each week:
dependency updates merged, security alerts answered, scheduled jobs green, and
the codebases audited while credit allows. The monthly and yearly passes are in
[monthly.md](monthly.md) and [yearly.md](yearly.md).

**Prerequisites:** the workspace
[setup-development-environment.md](../setup-development-environment.md#the-iglootools-workspace)
describes, and `gh` logged in with access to the organization. Every command
below runs from the workspace root.

## Bring the workspace up to date

```bash
uv run --no-sync iglootools workspace checkouts sync
uv run --no-sync iglootools workspace checkouts status
```

`sync` leaves a checkout holding work alone and says so: deal with it, or
expect the steps below to skip it.

## Merge the Renovate and Dependabot updates

```bash
uv run --no-sync iglootools workspace pull-requests renovate          # what merge-when-green would do
uv run --no-sync iglootools workspace pull-requests renovate --merge  # writes: merges the ones it would not refuse
```

- It lists Dependabot's security updates beside Renovate's routine ones, so a
  fix for a published advisory is merged in the same pass.
- For each pull request it refuses, open the failing check and fix the cause
  on its branch, or close it with the reason.
- Open each project's Dependency Dashboard issue and read its errors section:
  a lookup that fails there leaves a pin rotting with no pull request to show
  for it.

## Answer the security alerts

Dependabot opens security updates at once, outside Renovate's hold, as
[dependency-automation.md](../../guidelines/project-setup/dependency-automation.md#split-renovate-and-dependabot-by-job-not-by-ecosystem)
explains, and `workspace pull-requests renovate` merges them above. Dependabot
cannot open one for every alert, such as when the fix is a major release of a
transitive dependency, so list the alerts still open:

```bash
gh api '/orgs/iglootools/dependabot/alerts?state=open' \
  --jq '.[] | [.repository.name, .security_advisory.severity, .dependency.package.name] | @tsv'
```

An alert with no pull request needs a fix by hand, or a dismissal with its
reason.

## Check the scheduled jobs

The link checker and other scheduled workflows fail silently but for an email:

```bash
for d in */; do (cd "$d" && echo "== $d" && gh run list --branch main --status failure \
  --created ">=$(date -v-7d +%F)" --limit 5); done
```

## Audit a codebase, when credit remains

In each project's checkout, oldest full audit first
(`ls .iglootools/audits/*-full.md` shows the last one):

```text
/iglootools:audit-full
```

Then fix the findings as
[usage.md](../usage.md#fix-the-findings-of-an-audit) describes, one branch
and pull request per project.

## Check the result

`workspace pull-requests renovate` lists nothing it would merge, the alerts
command prints nothing, and the scheduled jobs loop prints no failure.
