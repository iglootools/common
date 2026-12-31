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
| `preflight.yml` | every pull request, pushes to `main` | job `preflight`: `iglootools repo checks preflight` |
| `check-links.yml` | weekly, Monday 18:00 UTC | `reusable-check-links.yml` over the guidelines and documentation |
| `uv-dependency-submission.yml` | pushes to `main` that change `uv.lock`, weekly, Monday 18:30 UTC | `reusable-uv-dependency-submission.yml`, which submits `uv.lock` to the dependency graph |
| `retry-scheduled-workflows.yml` | every 3 hours, dispatched by hand | `reusable-retry-scheduled-workflows.yml`, which runs `check-links.yml` again when GitHub had no runner free for it |
| `renovate-mise-lock.yml` | pushes to `renovate/**` branches | `reusable-renovate-mise-lock.yml`, which regenerates the locks and pushes them |
| `reusable-check-links.yml`, `reusable-renovate-mise-lock.yml`, `reusable-release.yml`, `reusable-demo.yml`, `reusable-uv-dependency-submission.yml`, `reusable-retry-scheduled-workflows.yml` | a caller | see [shared-workflows.md](../guidelines/project-setup/shared-workflows.md) |

The `main` ruleset requires the `preflight` job to pass before a pull request
merges ([GitHub Config](#github-config)).

## GitHub Config

The settings every iglootools repository shares, with the release tag ruleset
covering `iglootools--v*` beside `v*` (both are release tags, see
[releasing-and-publishing.md](releasing-and-publishing.md#releasing)), set in
`[tool.iglootools.github]` in `pyproject.toml`. What each is and why is in
[repository.md](../guidelines/project-setup/repository.md#apply-the-shared-github-settings-with-iglootools):

```bash
uv run --no-sync iglootools repo github-settings apply -n   # what differs
uv run --no-sync iglootools repo github-settings apply      # set it
```
