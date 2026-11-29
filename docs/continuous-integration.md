# Continuous Integration

The workflows that run on this repository, and the GitHub settings they and
its merges depend on.

<!-- toc -->
**On this page**

- [Workflows](#workflows)
- [GitHub Config](#github-config)
<!-- tocstop -->

## Workflows

Each workflow in `.github/workflows/` says what it does in its header. The
`reusable-*.yml` ones are the shared workflows the other projects call, and
this repository's own callers call them through a local path, so they run as
changed rather than as last released
([releasing-and-publishing.md](releasing-and-publishing.md#the-shared-workflows)).

| Workflow | Runs on | What it runs |
|---|---|---|
| `preflight.yml` | every pull request, pushes to `main` | job `preflight`: `mise run ci-preflight` |
| `check-links.yml` | weekly, Monday 18:00 UTC | `reusable-check-links.yml` over the guidelines and documentation |
| `renovate-mise-lock.yml` | pushes to `renovate/**` branches | `reusable-renovate-mise-lock.yml`, which regenerates the locks and pushes them |
| `reusable-check-links.yml`, `reusable-renovate-mise-lock.yml`, `reusable-release.yml`, `reusable-demo.yml`, `reusable-uv-dependency-submission.yml` | a caller | see [shared-workflows.md](../guidelines/project-setup/shared-workflows.md) |

The `main` ruleset requires the `preflight` job to pass before a pull request
merges ([GitHub Config](#github-config)).

## GitHub Config

Configured as
[repository.md](../guidelines/project-setup/repository.md#protect-the-default-branch-and-release-tags)
describes. Two rulesets:

- **`main`** (default branch): no deletion or force-push, changes through a pull
  request merged with a merge commit, and the `preflight` check (the job in
  `preflight.yml` that runs `ci-preflight`) must pass. It has to keep running on
  every pull request (no `paths` filter on its workflow), or a pull request it
  skips can never be merged. `integration_id` 15368 is GitHub Actions, which
  keeps a check with the same name from another app from satisfying the rule.
- **`release tags`** (`refs/tags/v*`, `refs/tags/iglootools--v*`): no deletion
  or update. Both prefixes are release tags — see
  [releasing-and-publishing.md](releasing-and-publishing.md#releasing).

Created with:

```bash
gh api --method POST repos/iglootools/common/rulesets --input - <<'JSON'
{
  "name": "main",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "pull_request", "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": false,
        "allowed_merge_methods": ["merge"] } },
    { "type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": false,
        "do_not_enforce_on_create": false,
        "required_status_checks": [{ "context": "preflight", "integration_id": 15368 }] } }
  ]
}
JSON

gh api --method POST repos/iglootools/common/rulesets --input - <<'JSON'
{
  "name": "release tags",
  "target": "tag",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/tags/v*", "refs/tags/iglootools--v*"], "exclude": [] } },
  "rules": [{ "type": "deletion" }, { "type": "update" }]
}
JSON
```

Verify with
`gh api repos/iglootools/common/rules/branches/main -q '[.[].type]'`, which
should print
`["deletion","non_fast_forward","pull_request","required_status_checks"]`.
