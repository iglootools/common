# GitHub Workflow Guidelines

The rules every file under `.github/workflows/` follows. Read it before adding
or editing a workflow. The workflows every project calls from this repository,
and the callers `iglootools github-workflows generate` writes for them, are in
[shared-workflows.md](shared-workflows.md), releasing to PyPI is in
[pypi-publishing.md](pypi-publishing.md), and Renovate and Dependabot are in
[dependency-automation.md](dependency-automation.md).

<!-- toc -->
**On this page**

- [Structure](#structure)
  - [Keep workflows thin: set up the toolchain, then run one `ci-*` task](#keep-workflows-thin-set-up-the-toolchain-then-run-one-ci--task)
  - [Name every workflow after its own file](#name-every-workflow-after-its-own-file)
  - [Say what each workflow does in a comment under `name:`](#say-what-each-workflow-does-in-a-comment-under-name)
  - [List every workflow in `docs/continuous-integration.md`](#list-every-workflow-in-docscontinuous-integrationmd)
  - [Name each job after the task it runs, without `ci-`](#name-each-job-after-the-task-it-runs-without-ci-)
  - [Lint every workflow with arbitre and the iglootools rules](#lint-every-workflow-with-arbitre-and-the-iglootools-rules)
- [Security](#security)
  - [Declare `permissions` on every job, at least privilege](#declare-permissions-on-every-job-at-least-privilege)
  - [Pin every action to a commit SHA, with the tag in a trailing comment](#pin-every-action-to-a-commit-sha-with-the-tag-in-a-trailing-comment)
- [Toolchain](#toolchain)
  - [Pin the mise version in every `jdx/mise-action` step, under a `# renovate:` marker](#pin-the-mise-version-in-every-jdxmise-action-step-under-a--renovate-marker)
  - [Prefer tools whose mise backend is lockable](#prefer-tools-whose-mise-backend-is-lockable)
  - [Pair `install: false` with `env: false`](#pair-install-false-with-env-false)
  - [Turn the mise cache off in a job that releases or publishes](#turn-the-mise-cache-off-in-a-job-that-releases-or-publishes)
- [Running](#running)
  - [Filter no trigger that runs the checks by path](#filter-no-trigger-that-runs-the-checks-by-path)
  - [Supersede runs that can be redone, but never a push to `main`](#supersede-runs-that-can-be-redone-but-never-a-push-to-main)
  - [Queue runs whose partial state cannot be redone](#queue-runs-whose-partial-state-cannot-be-redone)
  - [Offer a dry run on every workflow that cuts a release](#offer-a-dry-run-on-every-workflow-that-cuts-a-release)
  - [Build what a release triggers from its tag](#build-what-a-release-triggers-from-its-tag)
  - [Set `timeout-minutes` on every job](#set-timeout-minutes-on-every-job)
  - [Allow manual dispatch, except where it reaches production](#allow-manual-dispatch-except-where-it-reaches-production)
- [Rationale](#rationale)
  - [Name every workflow after its own file](#name-every-workflow-after-its-own-file-1)
  - [Pin every action to a commit SHA, with the tag in a trailing comment](#pin-every-action-to-a-commit-sha-with-the-tag-in-a-trailing-comment-1)
  - [Queue runs whose partial state cannot be redone](#queue-runs-whose-partial-state-cannot-be-redone-1)
<!-- tocstop -->

## Structure

### Keep workflows thin: set up the toolchain, then run one `ci-*` task

Build, check, test, package and demo logic lives in mise tasks, or in scripts
those tasks run. A job checks out, sets up mise, and runs a single
`mise run ci-<purpose>`.

**Why:** an inline `run:` line only runs on a runner, so reproducing a failure
means retyping YAML, and the next workflow that needs it copies it. A task runs
locally with the same command, and every workflow shares one definition.

**Checked by:** `lint-github-actions` (`job-name`, `one-ci-task`).

```yaml
steps:
  - uses: actions/checkout@<sha> # v7
  - uses: jdx/mise-action@<sha> # v5
    with:
      # renovate: datasource=github-releases depName=jdx/mise
      version: <version>
  - run: mise run ci-preflight
```

- The YAML keeps only what exists in GitHub Actions alone: triggers,
  permissions, concurrency, environments and secrets, OIDC, `timeout-minutes`,
  steps that are actions (checkout, `pypa/gh-action-pypi-publish`,
  `actions/upload-artifact`), packages only the runner image lacks, and steps
  that make sense only in CI, such as synthesizing a throwaway Test PyPI
  version.
- The test for anything else: if it would make sense on a developer's machine,
  it belongs in a task.
- A `ci-*` task chains ordinary tasks and adds no logic of its own, as
  [mise.md › Give each workflow job one `ci-*` task](mise.md#give-each-workflow-job-one-ci--task)
  describes.

### Name every workflow after its own file

`name:` is the filename's stem, verbatim: `name: preflight` in `preflight.yml`,
`name: renovate-mise-lock` in `renovate-mise-lock.yml`.

**Why:** GitHub addresses a workflow by filename in some places and by name in
others, and two workflows sharing a name share a concurrency group and cancel
each other. [Rationale](#name-every-workflow-after-its-own-file-1)

**Checked by:** `lint-github-actions` (`workflow-name`).

- By filename: the status-badge URL, the REST `/actions/workflows/{file}`
  endpoint, `gh workflow run`, and the workflow PyPI's trusted publisher names.
- By name: the Actions UI, the `workflows:` list of a `workflow_run` trigger,
  and `${{ github.workflow }}`.

### Say what each workflow does in a comment under `name:`

Follow `name:` with a comment saying what the workflow does and when it runs,
before `on:`:

```yaml
name: preflight

# Runs every lint and test on each pull request, push to main and tag, and
# checks that the package builds.

on:
```

**Why:** a workflow's file says how it runs, never what it is for, and the
trigger alone does not tell a reader whether a failed run matters.

**Checked by:** `lint-github-actions` (`workflow-description`).

- Say why the workflow exists where that is not obvious: what breaks without
  it, as the header of `reusable-uv-dependency-submission.yml` does.

### List every workflow in `docs/continuous-integration.md`

Give `docs/continuous-integration.md` (`CONTRIBUTING.md` in a repository with no
`docs/`) a `## Workflows` section with one table row per workflow:
what triggers it and what it runs, a `ci-*` task or a shared workflow. Name the
file in the first cell, in backticks. Workflows that run together, such as the
release chain, may share a row.

```markdown
| Workflow | Runs on | What it runs |
|---|---|---|
| `preflight.yml` | every pull request, pushes to `main`, every tag | job `preflight`: `mise run ci-preflight`; job `build`: `mise run ci-build` |
| `check-links.yml` | weekly | the shared link checker, which files an issue with what it finds |
```

**Why:** a contributor looking up which checks CI runs, or why a run failed,
finds them in one place instead of opening every workflow. Common's own
[continuous-integration.md](../../docs/continuous-integration.md#workflows) is a
working example.

**Checked by:** `lint-github-actions` (`ci-section-missing`,
`workflow-unlisted`, `listed-workflow-missing`).

- Say below the table which jobs the `main` ruleset requires, linking the
  `## GitHub Config` section beside it that applies it
  ([continuous-integration.md](../documentation/documents/continuous-integration.md#record-repository-settings-as-commands-in-one-place)).

### Name each job after the task it runs, without `ci-`

The job that runs `ci-preflight` is `preflight`; the one that runs `ci-build` is
`build`.

**Why:** a failing check in a pull request then names the command that
reproduces it: `mise run preflight`.

**Checked by:** `lint-github-actions` (`job-name`, `one-ci-task`).

- Where a workflow splits `preflight` across parallel jobs, each job takes its
  own task's name (`preflight-quick`, `test-docker`), and the job that waits on
  all of them, failing unless they all passed, is `preflight`.
- The workflow that runs on every pull request is `preflight.yml`, with
  `name: preflight`, holding the `preflight` job. A project that builds a
  package adds a `build` job there, running `ci-build`, so every pull request
  proves the package builds and passes `build-verify`; the merge waits on it, as
  [repository.md › Protect the default branch and release tags](repository.md#protect-the-default-branch-and-release-tags)
  says. Its checkout fetches what
  the version scheme needs, as the publish job's does
  ([pypi-publishing.md](pypi-publishing.md#check-out-the-released-commit-with-its-history-and-tags)).
  Nothing is called `test`, `ci` or `check` that runs more than tests, CI
  plumbing or one check.
- A job that goes on to an action after its task, such as publishing what
  `ci-build` built, is named after what it delivers (`pypi-publish`), not the
  task.
- The job name is the check name a ruleset requires, so renaming a required job
  changes the ruleset too, in the order
  [repository.md › Protect the default branch and release tags](repository.md#protect-the-default-branch-and-release-tags)
  gives.

### Lint every workflow with arbitre and the iglootools rules

Pin [arbitre](https://arbitre.jdx.dev) and shellcheck in `[tools]`; the
`lint-github-actions` check runs
[`iglootools github-workflows lint`](../iglootools-usage.md) wherever there are
workflows:

```toml
[tools]
arbitre = "<version>"
shellcheck = "<version>"
```

**Why:** a workflow is only parsed when GitHub runs it, so a misspelled
expression, an unknown action input or an unquoted `$VAR` in a `run:` script
otherwise surfaces as a failed run after the merge, or on the next release.
arbitre, a descendant of [actionlint](https://github.com/rhysd/actionlint)
(it was jactionlint, a fork of it, until its 3.0.0 rewrite), runs all of
actionlint's checks and adds the security audits of
[zizmor](https://github.com/zizmorcore/zizmor): script injection, token
permissions, dangerous triggers, cache poisoning, unpinned actions. Those are
mistakes no run exposes, so nothing else catches them.

**Checked by:** `lint-github-actions`.

- **mise knows the name `arbitre` from 2026.12.11**, so the workflows pin that
  release or a later one
  ([Pin the mise version](#pin-the-mise-version-in-every-jdxmise-action-step-under-a--renovate-marker)).

- **The project's settings are `.github/arbitre.yaml`.** The command fails
  while a `.github/jactionlint.yaml` is left, naming the `git mv` that renames
  it, rather than lint without the `ignores:` it holds.

- It lints every tracked `.yml` and `.yaml` file directly under
  `.github/workflows/`, and runs shellcheck on each `run:` script, at the
  severity
  [mise.md › Lint every shell script with shellcheck](mise.md#lint-every-shell-script-with-shellcheck)
  sets. It fails when shellcheck is missing, where arbitre alone would skip
  those scripts with a note and pass.

- It also gives arbitre every other file arbitre checks:
  `.github/dependabot.yml`, each tracked composite action (`action.yml` in any
  directory), and the Actions lock file, `.github/workflows/actions.lock`. A
  mistake in `dependabot.yml` otherwise shows only on Dependabot's next run, in
  a log nobody reads. The rules below judge the workflows alone.

- Keep arbitre's `default` profile: leave `profile:` out of the project's
  `.github/arbitre.yaml`. `correctness` drops the security rules, and
  `pedantic` adds opinionated ones whose findings are mostly noise.

- The command layers the project's `.github/arbitre.yaml` over settings
  shipped with it, which raise to errors the `pedantic` rules this file asks
  for: `missing-version-comment`, `undocumented-permissions`,
  `unused-workflow-input` and `unused-workflow-secret`, and cap
  `timeout-minutes` with `timeout-too-long`. Its project file still wins, for
  an `ignores:` entry or a level.

- Then it checks the rules arbitre has no check for, each finding naming its
  rule:

  <!-- BEGIN RULES: generated by `mise run rule-tables`, do not edit by hand -->

  | Rule | Checks |
  |---|---|
  | `workflow-name` | [Name every workflow after its own file](#name-every-workflow-after-its-own-file) |
  | `workflow-description` | [Say what each workflow does](#say-what-each-workflow-does-in-a-comment-under-name) |
  | `ci-section-missing`, `workflow-unlisted`, `listed-workflow-missing` | [List every workflow](#list-every-workflow-in-docscontinuous-integrationmd) |
  | `job-name`, `one-ci-task` | [Name each job after the task it runs](#name-each-job-after-the-task-it-runs-without-ci-), [one `ci-*` task](#keep-workflows-thin-set-up-the-toolchain-then-run-one-ci--task) |
  | `mise-version-pin` | [Pin the mise version](#pin-the-mise-version-in-every-jdxmise-action-step-under-a--renovate-marker) |
  | `mise-install-env` | [Pair `install: false` with `env: false`](#pair-install-false-with-env-false) |
  | `manual-dispatch`, `dispatch-hint` | [Allow manual dispatch](#allow-manual-dispatch-except-where-it-reaches-production) |
  | `concurrency-main` | [Supersede runs that can be redone, but never a push to `main`](#supersede-runs-that-can-be-redone-but-never-a-push-to-main) |
  | `reusable-concurrency` | [Keep triggers and concurrency in the caller](shared-workflows.md#keep-triggers-and-concurrency-in-the-caller) |
  | `version-input` | [Pass the mise version as an input named `version`](shared-workflows.md#pass-the-mise-version-as-an-input-named-version) |
  | `uv-locked` | [Assert the lock in CI with `UV_LOCKED=1`](python-tooling.md#assert-the-lock-in-ci-with-uv_locked1-and-in-lint-with-uv-lock---check), in a project with `uv.lock` |
  | `release-queue` | [Queue runs whose partial state cannot be redone](#queue-runs-whose-partial-state-cannot-be-redone), in a workflow that publishes to PyPI, calls the shared release workflow, or runs `ci-release`, `ci-publish` or `ci-deploy` |
  | `release-dry-run` | [Offer a dry run on every workflow that cuts a release](#offer-a-dry-run-on-every-workflow-that-cuts-a-release), in a workflow with `workflow_dispatch` that calls the shared release workflow or runs `ci-release` |
  | `trusted-publishing` | [Publish with trusted publishing, never an API token](pypi-publishing.md#publish-with-trusted-publishing-never-an-api-token) |
  | `release-checkout` | [Check out the released commit, with its history and tags](pypi-publishing.md#check-out-the-released-commit-with-its-history-and-tags) |
  | `shared-workflow-tag` | [Pin `uses:` to the commit a `v*` tag names](shared-workflows.md#pin-uses-to-the-commit-a-v-tag-names): the trailing comment names the plain `v*` tag |
  | `shared-workflow-used` | [Call the shared link checker instead of copying it](shared-workflows.md#call-the-shared-link-checker-instead-of-copying-it), [the lock regenerator](shared-workflows.md#call-the-shared-lock-regenerator-on-renovate-branches) where there is a `mise.lock`, and [the dependency graph submission](shared-workflows.md#submit-a-uv-projects-dependency-graph-through-the-shared-workflow) where there is a `uv.lock`; reported at `.github/workflows`, with no comment to silence it |
  | `path-filter` | [Filter no trigger that runs the checks by path](#filter-no-trigger-that-runs-the-checks-by-path), reported at the trigger |
  | `dependency-submission` | [The caller of the dependency graph submission](shared-workflows.md#submit-a-uv-projects-dependency-graph-through-the-shared-workflow) runs on a push to `main` that changes `uv.lock` and on a schedule, grants `contents: write` on its job and nothing at workflow level, and holds no other job |

  <!-- END RULES -->

- Silence one of those findings with a comment naming the rule and the reason,
  at the end of the line it is reported at, or alone on the line above. A
  finding about the whole workflow is reported at `name:`:

  ```yaml
  name: deploy # iglootools: ignore=manual-dispatch a manual run deploys to production
  ```

- Fix a finding, or silence one in `.github/arbitre.yaml` under `ignores:`,
  scoped by `file:` (and `job:` or `step:` where that narrows it) to the place
  it concerns, with the reason in `reason:`. The entry matches the workflow's
  structure, not a line, so a Renovate bump does not drop it.

```yaml
ignores:
  - rule: dangerous-triggers
    file: .github/workflows/publish.yml
    reason: >-
      workflow_run names only this repository's own release workflow, which
      needs write access to start; see pypi-publishing.md in iglootools/common.
```

## Security

### Declare `permissions` on every job, at least privilege

Every job carries a `permissions` block listing only what it uses. Comment each
`write` with what the job writes.

**Why:** a job without one inherits the repository's default token permissions,
read-write in older repositories and read-only in new organizations, so the same
workflow fails in one repository or quietly holds write access in the next. The
default is
[kept read-only](repository.md#keep-the-default-workflow-token-read-only-and-unable-to-approve)
too, as a floor, not in place of the block.

**Checked by:** `lint-github-actions`.

**Not checked:** arbitre accepts a workflow-level block in place of each job's,
and cannot tell a read grant the job does not use.

```yaml
jobs:
  preflight:
    permissions:
      contents: read
```

- A block replaces the default completely: every scope it omits is set to none.
  A job that declares `id-token: write` to publish also needs `contents: read`
  to check out.
- Declare `contents: read` even where it seems to work without it.
  `actions/checkout` needs it only in a private repository: a public one falls
  back to an anonymous clone. A workflow verified in a public repository passes
  without it and then fails in a private one with
  `fatal: repository not found`.
- A called workflow's `permissions` is only a ceiling, as
  [shared-workflows.md › Declare permissions in the caller](shared-workflows.md#declare-permissions-in-the-caller)
  describes.

### Pin every action to a commit SHA, with the tag in a trailing comment

```yaml
- uses: actions/checkout@<sha> # v7
```

**Why:** a tag or branch can be repointed at new code that every workflow then
runs with no diff to review. The trailing comment is what Renovate reads to
update the pin.
[Rationale](#pin-every-action-to-a-commit-sha-with-the-tag-in-a-trailing-comment-1)

**Checked by:** `lint-github-actions`.

- A branch ref such as `pypa/gh-action-pypi-publish@release/v1` is pinned too,
  with the branch name as the comment.
- The shared Renovate preset, [renovate/base.json](../../renovate/base.json),
  pins newly added actions and keeps undatable digest updates from freezing.
  Extend it as
  [dependency-automation.md › Extend the shared Renovate presets](dependency-automation.md#extend-the-shared-renovate-presets)
  describes, rather than configuring either by hand.

## Toolchain

### Pin the mise version in every `jdx/mise-action` step, under a `# renovate:` marker

Set `version:` to the version `[tools]` was locked with locally, directly under
the marker comment:

```yaml
- uses: jdx/mise-action@<sha> # v5
  with:
    # renovate: datasource=github-releases depName=jdx/mise
    version: <version>
```

**Why:** without `version:` the action installs the latest mise, so the
toolchain resolver changes on whatever night mise ships, and `mise.lock` cannot
cover the binary that reads it. The marker is the pin's updater: Renovate's
`github-actions` manager reads no action inputs.

**Checked by:** `lint-github-actions` (`mise-version-pin`).

- The custom manager in [renovate/base.json](../../renovate/base.json) matches
  the marker followed by a literal `version:` line. A bare `version:` is the pin
  nothing updates that
  [security.md › Supply Chain](../cross-cutting-concerns/security.md#supply-chain)
  warns about.

### Prefer tools whose mise backend is lockable

Check with `mise registry <tool>`: a backend such as `aqua:` records
per-platform URLs and checksums in `mise.lock`, while `vfox:` records none and
`mise lock` cannot generate them.

**Why:** an unlockable tool makes `mise install --locked` fail on a fresh
runner, which forces `install: false` into every workflow and gives up checksum
and attestation verification for all tools to accommodate one.

**Not checked:** it takes judgement: whether a tool with no lockable backend is
worth giving up its checksums.

- The one legitimate `install: false` is a workflow that runs where `mise.toml`
  is deliberately ahead of `mise.lock`: the
  [lock regenerator](shared-workflows.md#call-the-shared-lock-regenerator-on-renovate-branches)
  on Renovate branches.

### Pair `install: false` with `env: false`

A `jdx/mise-action` step that skips the install also skips exporting mise's
environment.

**Why:** after setup, `jdx/mise-action` exports mise's `[env]`, and a template
that resolves through the installed toolset, such as the `UV_PYTHON` pin
[python-tooling.md](python-tooling.md#pin-uv-to-mises-interpreter-by-absolute-path)
requires, fails with ``Field `python` is not defined`` when nothing is
installed, taking the setup step down.

**Checked by:** `lint-github-actions` (`mise-install-env`).

- A project with no `{{ tools.* }}` template works without `env: false`, which
  is how the pairing gets dropped from a copy and stays latent until someone
  adds one.
- Nothing is lost: a workflow that skips the install needs the mise binary and
  the config, not a tool environment. A step that needs one variable restates
  it.

### Turn the mise cache off in a job that releases or publishes

Set `cache: false` on the `jdx/mise-action` step of a job that tags a release,
publishes a package or deploys, or that runs on a pushed tag:

```yaml
- uses: jdx/mise-action@<sha> # v5
  with:
    # renovate: datasource=github-releases depName=jdx/mise
    version: <version>
    # No cache in a publishing job (workflows.md › Turn the mise cache off).
    cache: false
```

**Why:** the cache is shared with every other run on the branch, so a tool
tampered with in an entry written by a less trusted job, such as one running a
compromised dependency, would build the release. Installing from `mise.lock`
instead checks every tool's checksum. arbitre's `cache-poisoning` rule
fails the job otherwise.

**Checked by:** `lint-github-actions`.

- The cost is a fresh install in a job that runs once per release.

## Running

### Filter no trigger that runs the checks by path

A workflow that runs the project's checks, through `ci-preflight`, `ci-build`,
or a `preflight`, `lint` or `test` task, sets no `paths:` or `paths-ignore:` on
its `push`, `pull_request` or `pull_request_target` trigger.

**Why:** a path filter skips the whole run for a change it leaves out: a
`paths-ignore: ['**.md']` skips the Markdown lints on the change they check,
and no filter covers the tests, which can read any file. A required check that
never starts also leaves the pull request unable to merge.

**Checked by:** `lint-github-actions` (`path-filter`).

- `iglootools repo checks` lists the files each check reads.
- A workflow that runs no check may filter: the
  [dependency graph submission](shared-workflows.md#submit-a-uv-projects-dependency-graph-through-the-shared-workflow)
  runs only when `uv.lock` changes.

### Supersede runs that can be redone, but never a push to `main`

Every workflow has a concurrency group. A workflow whose half-finished run a
later run can redo from scratch uses this group, which cancels the run in flight
for a pull request or tag and gives every commit on `main` its own:

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref == 'refs/heads/main' && format('main-{0}', github.event.workflow_run.head_sha || github.sha) || github.ref }}
  cancel-in-progress: true
```

**Why:** a superseded run costs only the compute already spent, and a per-commit
group on `main` means every commit there still gets a complete run.

**Checked by:** `lint-github-actions` (`concurrency-main`).

- It covers anything that only reads and reports (preflight, lint, link check,
  build) and anything that writes somewhere a later run overwrites wholesale: a
  container tag, a docs site, a preview environment rebuilt on every deploy.
- `github.event.workflow_run.head_sha` comes before `github.sha` because, for a
  `workflow_run` event, `github.sha` is the default branch's head, not the
  triggering commit. Keyed on it, every `workflow_run` run lands in one group
  and cancels the one already going. The term is inert elsewhere, so use the
  expression verbatim everywhere.
- Interpolate `github.workflow` once, outside the `format()`. Inside it as well,
  the group reads `preflight-preflight-main-…`, which is hard to recognise in
  the API.
- A workflow that only runs on branches may key on the ref alone, as the lock
  regenerator's caller does (`renovate-mise-lock-${{ github.ref }}` with
  `cancel-in-progress: true`): one run per branch, the newest push winning.

### Queue runs whose partial state cannot be redone

When a run killed partway leaves state that no later run can redo, such as
publishing to PyPI, deploying to production, or creating tags and releases,
queue instead:

```yaml
concurrency:
  group: ${{ github.workflow }}
  cancel-in-progress: false
```

**Why:** PyPI files are immutable, so a publish cancelled between two uploads
leaves that version permanently half-populated, and the only way out is a new
version number. [Rationale](#queue-runs-whose-partial-state-cannot-be-redone-1)

**Checked by:** `lint-github-actions` (`release-queue`).

- The test is whether the write can be replayed, not whether it is external.
- The key carries no ref or sha, so runs aimed at the same version from
  different triggers (a tag push, `workflow_run`, a manual dispatch) cannot
  overlap.
- GitHub keeps at most one run pending per group: a third arrival replaces the
  pending run, never the running one.
- A GitHub Pages deployment keeps the fixed `group: pages`, the documented
  convention for that action.

### Offer a dry run on every workflow that cuts a release

A workflow that tags a release and can be started by hand declares a boolean
`dry-run` input on `workflow_dispatch` and passes it on, to the shared release
workflow under `with:` or to `ci-release` as `--dry-run`:

```yaml
on:
  # gh workflow run release.yml -f dry-run=true # preview the next version and notes
  workflow_dispatch:
    inputs:
      dry-run:
        description: Print the next version and its release notes; tag and release nothing.
        type: boolean
        default: false
  repository_dispatch:

jobs:
  release:
    uses: iglootools/common/.github/workflows/reusable-release.yml@<sha> # v<version>
    with:
      dry-run: ${{ inputs.dry-run == true }}
```

**Why:** a release cannot be taken back, and the version and notes it would
produce depend on the commits since the last tag: a dry run shows both from the
real workflow, on the real history, before anything is pushed.

**Checked by:** `lint-github-actions` (`release-dry-run`).

- `inputs.dry-run == true` is false under `repository_dispatch`, which has no
  inputs, so an API trigger always releases, and the shared workflow's boolean
  input never receives an empty value.
- A dry run completes successfully, so what listens for the release's completion
  still starts; it finds no new tag and skips
  ([Build what a release triggers from its tag](#build-what-a-release-triggers-from-its-tag)).
- Publishing has its own rehearsal, Test PyPI's `publish-test.yml`
  ([pypi-publishing.md](pypi-publishing.md)); a dry run covers the release that
  starts it.
- `iglootools github-workflows lint` checks it (`release-dry-run`).

### Build what a release triggers from its tag

A job that a release starts (publish, demo, a site deploy) resolves the
release's `v*` tag and checks it out, right after `actions/checkout`: the tag a
dispatch names, otherwise the `v*` tag on the commit the run started on.
`iglootools github-workflows checkout-release` does both, after a
`jdx/mise-action` step that installs only `python uv`:

```yaml
- name: Check out the release tag
  id: release
  env:
    REQUESTED: ${{ inputs.tag || github.event.client_payload.tag }}
  run: uv run iglootools github-workflows checkout-release --tag "$REQUESTED"
```

Later steps carry `if: steps.release.outputs.skip != 'true'`. nbkp's
[publish.yml](https://github.com/iglootools/nbkp/blob/main/.github/workflows/publish.yml)
is a working example.

**Why:** a run dispatched on a branch otherwise builds that branch's head, which
moves on with every merge, so a re-run publishes whatever `main` has become
under the release's name. Passing the tag as `--ref` avoids it only where the
job may run from a tag: an environment that accepts only `main`, as a GitHub
Pages deployment usually does, refuses that run.

**Not checked:** a check is not written yet: it would require the
`checkout-release` step right after `actions/checkout` in a job a release
starts.

- **Where the tag comes from.** A `tag` input on `workflow_dispatch`
  (`gh workflow run publish.yml -f tag=v1.2.0`), or `client_payload.tag` for
  `repository_dispatch`. Without one, the commit the checkout landed on: a
  `workflow_run` checks out the release run's `head_sha`
  ([pypi-publishing.md](pypi-publishing.md#check-out-the-released-commit-with-its-history-and-tags)),
  and a pushed tag or `--ref v1.2.0` checks out the tagged commit.
- **When there is no tag.** A `workflow_run` skips the rest of the job: the
  release run released nothing, as a dry run does. A manual publish or deploy
  fails, saying how to pass the tag. A manual demo records the branch head,
  which is how a change to the demo is tried out: pass `--allow-untagged`.
- **It refuses a tag the repository does not have**, or one not shaped
  `v<digit>…`. Pass the input through `env:`; never interpolate `${{ }}` into
  `run:`, where a crafted value becomes shell.
- **Install the rest after it**, under the same `if:`: a run with nothing to
  build stops before installing tools it would not use.

### Set `timeout-minutes` on every job

Size one job-level timeout to the job (`timeout-minutes: 10` for most), rather
than per-step timeouts.

**Why:** a hung step, such as a stalled `apt-get` or a network call that never
returns, otherwise runs until GitHub's 6-hour default, wasting minutes and
delaying feedback.

**Checked by:** `lint-github-actions`.

- arbitre's `missing-timeout` fails a job without one. A job that calls a
  reusable workflow is exempt: GitHub does not allow the key there.
- The shared settings cap it at 30 minutes (`timeout-too-long`). A job that
  needs longer says why, with `# arbitre ignore=timeout-too-long <reason>`
  on the line above it.

### Allow manual dispatch, except where it reaches production

Give every workflow `workflow_dispatch` and `repository_dispatch` triggers,
unless a manual run could affect production, with a comment above them saying
how to start and follow a run:

```yaml
on:
  # Manually trigger the workflow using
  # gh workflow run preflight.yml # --ref <branch>
  # gh run list --workflow preflight.yml # --branch <branch>
  workflow_dispatch:
  repository_dispatch:
```

**Why:** a workflow that can be run on demand, from the Actions UI, the API or
`gh workflow run <file> --ref <branch>`, can be tested and debugged without a
dummy push.

**Checked by:** `lint-github-actions` (`manual-dispatch`, `dispatch-hint`).

- A reusable workflow takes neither: it runs only when called, and its caller
  has them. Nor does a caller of the
  [lock regenerator](shared-workflows.md#call-the-shared-lock-regenerator-on-renovate-branches),
  which pushes to the branch it runs on, so a manual run anywhere but a
  Renovate branch would push there.

- `publish.yml` keeps `workflow_dispatch` deliberately, to re-run a publish that
  never happened, as
  [pypi-publishing.md](pypi-publishing.md#chain-publish-to-release-with-workflow_run-and-also-listen-for-v-tags)
  describes.

## Rationale

### Name every workflow after its own file

Holding a mapping between file and name in your head is the small cost. Two
failures make it more than tidiness. A workflow with no `name:` gets
`github.workflow` set to its path, so its concurrency group silently changes
shape. Two workflows that share a `name:` share a `github.workflow`, which puts
them in the same concurrency group: with `cancel-in-progress: true` they cancel
each other, for no reason visible in either file. Filenames cannot collide
within a directory, so deriving the name from the file makes that collision
impossible.

### Pin every action to a commit SHA, with the tag in a trailing comment

A tag is a mutable pointer: whoever controls the action's repository can repoint
`v4` at new code, and every workflow that references it runs that code on its
next run. A branch ref is worse, since moving is what a branch is for. A commit
SHA is the only ref that cannot be repointed. The trailing comment is what turns
the pin from frozen into updatable: Renovate reads it to learn which version the
SHA stands for, and proposes the next one.

### Queue runs whose partial state cannot be redone

A deployment cancelled mid-rollout leaves part of the fleet on the new build and
the rest on the old, which no re-run reconstructs, because it cannot know how
far the killed run got. A release cancelled between the tag and the GitHub
release leaves a tag with no release. What these share is that the second
attempt cannot start from a clean slate. Waiting for the run ahead is cheap by
comparison.
