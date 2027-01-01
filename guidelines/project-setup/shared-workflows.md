# Shared Workflow Guidelines

Six workflows are identical across projects, so they live in this repository as
`reusable-*.yml` and each project calls them from a thin stub, which
`iglootools repo github-workflows generate` writes from a template. Read this
before adding or editing a caller of one, or `[tool.iglootools.workflows]`. The
rules every workflow follows are in [workflows.md](workflows.md); changing a
shared workflow here is in
[docs/releasing-and-publishing.md](../../docs/releasing-and-publishing.md#the-shared-workflows).
Publishing to PyPI stays in each project:
[Keep publishing in the project](#keep-publishing-in-the-project).

<!-- toc -->
**On this page**

- [Call any shared workflow the same way](#call-any-shared-workflow-the-same-way)
  - [Generate the callers, and never edit one by hand](#generate-the-callers-and-never-edit-one-by-hand)
  - [Pin `uses:` to the commit a `v*` tag names](#pin-uses-to-the-commit-a-v-tag-names)
  - [Declare permissions in the caller](#declare-permissions-in-the-caller)
  - [Keep triggers and concurrency in the caller](#keep-triggers-and-concurrency-in-the-caller)
  - [Pass the mise version as an input named `version`](#pass-the-mise-version-as-an-input-named-version)
- [The shared workflows](#the-shared-workflows)
  - [Call the shared link checker instead of copying it](#call-the-shared-link-checker-instead-of-copying-it)
  - [Call the shared lock regenerator on Renovate branches](#call-the-shared-lock-regenerator-on-renovate-branches)
  - [Push the regenerated lock as the iglootools GitHub App](#push-the-regenerated-lock-as-the-iglootools-github-app)
  - [Submit a uv project's dependency graph through the shared workflow](#submit-a-uv-projects-dependency-graph-through-the-shared-workflow)
  - [Re-inspect the submission action on every version bump](#re-inspect-the-submission-action-on-every-version-bump)
  - [Call the shared release workflow](#call-the-shared-release-workflow)
  - [Call the shared demo recorder](#call-the-shared-demo-recorder)
  - [Retry a failed scheduled run by its type of failure](#retry-a-failed-scheduled-run-by-its-type-of-failure)
  - [Keep publishing in the project](#keep-publishing-in-the-project)
<!-- tocstop -->

## Call any shared workflow the same way

### Generate the callers, and never edit one by hand

The `workflows` generator writes each caller the project's files call for, from
the template common ships for it:

| Workflow | Generated in |
|---|---|
| `check-links.yml` | every project |
| `renovate-mise-lock.yml` | a project with a `mise.lock` |
| `uv-dependency-submission.yml` | a project with a `uv.lock` |
| `release.yml` | a Python package, common aside |
| `demo.yml` | a project with a demo script, `demo/demo.sh` unless `[tool.iglootools.demo] script` names another |
| `retry-scheduled-workflows.yml` | a project with a `[tool.iglootools.workflows.retry.<name>]` table |

**Why:** copies written by hand drifted apart in their triggers and concurrency
groups, with nothing failing. Generated, a fix to a caller reaches every project
with the release it adopts, and a hand edit fails the build.
[ADR-010](../../docs/architecture-decision-record.md#adr-010--generate-the-shared-workflows-callers-from-templates-in-common)
says what was generated and what was not.

**Checked by:** `lint-workflows`.

- **`iglootools repo github-workflows generate`** regenerates them, as part of
  `iglootools repo checks gen`. The `lint-workflows` check, part of `lint`,
  fails when one is missing or differs from what the generator writes. Each
  starts with a comment saying so.
- **The pin is the release `uv.lock` resolved the iglootools command to**, which
  `lint-common-pins` keeps in step with the other pins; in common, a local path.
  The mise version is kept from the file, where Renovate moves it, and a new
  file takes the newest one the project's other workflows pin. Renovate's bumps
  of both therefore pass the check.
- **`iglootools repo pins adopt`** writes them as the release generates them,
  and lists a new one in the `## Workflows` table
  ([workflows.md](workflows.md#list-every-workflow-in-docscontinuous-integrationmd)).
  A caller it cannot generate is left for `lint-workflows` to report on the pull
  request.
- **A project sets two values, when the defaults do not fit:** the demo's
  system packages, in `[tool.iglootools.demo] apt-packages`, and the files the
  link checker checks, in `[tool.iglootools.links] paths`
  ([iglootools-cli.md](iglootools-cli.md#configure-it-in-tooliglootools-only-where-the-defaults-do-not-fit)).
- **A project that writes a caller itself, or wants none, lists it** in
  `[tool.iglootools.workflows] hand-written`, which the generator then leaves
  alone, and records the
  [exception](../applying-the-guidelines.md#documented-exceptions) in its
  `docs/guidelines.md`.
- `preflight.yml`, `publish.yml` and `publish-test.yml` are not generated: their
  jobs differ between projects, and publishing stays the project's own
  ([below](#keep-publishing-in-the-project)).

### Pin `uses:` to the commit a `v*` tag names

Pin the ref to a full commit SHA, with the version in a trailing comment:
`uses: iglootools/common/.github/workflows/<workflow>.yml@<sha> # v<version>`.

**Why:** a tag or branch ref here would change what CI does in every project at
once, with no diff anywhere to review. The trailing comment is what Renovate
reads to raise the update pull request.

**Checked by:** `lint-github-actions`.

- Resolve the SHA for a release with:

  ```bash
  gh api repos/iglootools/common/commits/v<version> --jq .sha
  ```

- Not `git ls-remote … refs/tags/v<version>`: for an annotated tag it returns
  the tag object's SHA, which also looks right, but Actions resolves `uses:` to
  a commit. Dereference it as `'refs/tags/v<version>^{}'`, or use the API call.

- Use the plain `v<version>` tag, not `iglootools--v<version>`:
  [releasing-and-publishing.md › Releasing](../../docs/releasing-and-publishing.md#releasing)
  says why there are two.

- This repository's own callers use a local path ref
  (`./.github/workflows/<workflow>.yml`), so it exercises each workflow as
  changed rather than as last released.

### Declare permissions in the caller

The calling job declares every permission the shared workflow needs. The
`permissions` block in the called workflow is a ceiling on what the caller
granted, never a grant of its own.

**Why:** a permission declared only in the shared workflow is never granted, and
the job fails at the step that needed it, for the link checker only on a run
that found a broken link.

**Checked by:** `lint-workflows`. **Not checked:** outside the repository.

- Each working example linked below shows its block. The header of each
  `reusable-*.yml` says what each grant is for.
- Declare the whole block: omitted scopes become none, and `contents: read`
  fails only in private repositories, as
  [workflows.md › Declare `permissions` on every job](workflows.md#declare-permissions-on-every-job-at-least-privilege)
  describes.

### Keep triggers and concurrency in the caller

The stub holds the `on:` triggers and the `concurrency` group, even where the
expression is the same in every project.

**Why:** concurrency governs the run the triggers create, and the triggers are
the caller's. A group defined in the called workflow depends on how GitHub
resolves `github.workflow` across the call boundary, and getting that wrong
groups unrelated workflows and cancels them silently.

**Checked by:** `lint-github-actions`.

- Pick the group by
  [workflows.md › Supersede runs that can be redone](workflows.md#supersede-runs-that-can-be-redone-but-never-a-push-to-main)
  and
  [Queue runs whose partial state cannot be redone](workflows.md#queue-runs-whose-partial-state-cannot-be-redone).

### Pass the mise version as an input named `version`

A shared workflow that sets up mise takes the caller's mise version as an input
named `version`, written under the `# renovate:` marker:

```yaml
with:
  # renovate: datasource=github-releases depName=jdx/mise
  version: <the version mise.lock was generated with>
```

**Why:** the version has to match the one the project's `mise.lock` was
generated with, which is a per-project fact. The preset's custom manager reads
the pin only from a literal `version:` line under the marker
([workflows.md › Pin the mise version](workflows.md#pin-the-mise-version-in-every-jdxmise-action-step-under-a--renovate-marker)),
so any other name, such as `mise-version`, silently freezes the pin.

**Checked by:** `lint-github-actions`.

## The shared workflows

### Call the shared link checker instead of copying it

The generator writes the caller, `check-links.yml`, from its
[template](../../src/iglootools/standards/githubworkflows/templates/check-links.yml).

**Why:** a fix to the lychee invocation or the report then reaches every project
through one version bump.

**Checked by:** `lint-github-actions`.

- It keeps one report open at a time: a run that finds broken links updates the
  open issue titled with the caller's `issue-title`, or files one, and a run
  that finds none closes it. An open report is always current, and closing one
  by hand is safe.
- It needs the caller's mise version, as `version`: it installs python and uv
  to run `iglootools repo github-workflows link-report`, which reads the report.
- Without `issues: write` the run fails with a 403 only when it finds a broken
  link, which is the moment the report was wanted.
- It checks every Markdown file by default. `[tool.iglootools.links] paths`
  narrows that to a list of globs, such as `["./docs/**/*.md", "./README.md"]`,
  for a project whose other pages link to sites that refuse a runner. A glob
  holds no space or quote: the shared workflow takes them as one string.
- `.lycheeignore` stays in the caller, since the shared workflow checks out the
  calling repository. List there the hosts that answer a browser but never a
  GitHub-hosted runner. They are blocked, not slow: a longer `--timeout` only
  delays the same failure, which hides a genuine 404 among known ones.

### Call the shared lock regenerator on Renovate branches

The generator writes the caller, `renovate-mise-lock.yml`, from its
[template](../../src/iglootools/standards/githubworkflows/templates/renovate-mise-lock.yml).

**Why:** Renovate's hosted runner has no `mise`, so it bumps `mise.toml` but
cannot regenerate `mise.lock`, and every tool bump stays red until someone runs
it by hand.

**Checked by:** `lint-github-actions`.

- It regenerates `uv.lock` too, when the repository has one. Renovate does not
  re-lock a pin its regex custom manager bumps, such as
  `build-constraint-dependencies`; why that leaves `uv.lock` stale is in
  [python-tooling.md](python-tooling.md#pin-the-build-backend-explicitly).
  It regenerates `build-constraints.txt` as well, when the repository has one,
  for the same reason
  ([python-tooling.md](python-tooling.md#check-the-published-builds-backend-against-hashes)).
- It runs `dprint fmt` when the repository has a `dprint.json`, and commits what
  it changed with the lock files. Renovate writes `mise.toml`, `dprint.json`,
  `renovate.json` and the workflows in its own style, and without this
  `dprint check` holds its pull request red until someone runs
  `iglootools repo checks fmt` on the branch.
- It runs `rumdl fmt .` when the repository has a `.rumdl.toml`. Renovate never
  edits Markdown, but a rumdl bump can bring a rule the Markdown already there
  breaks, as 0.3.5's MD076 did in every project at once. A rule `rumdl fmt`
  cannot fix still holds the pull request red.
- The caller declares nothing extra for any of them: uv, Python, dprint and
  rumdl come from its `mise.toml`.
- It sets up mise with `install: false` and `env: false`, the one legitimate use
  ([workflows.md](workflows.md#pair-install-false-with-env-false)).
- It pushes as the iglootools GitHub App, which the caller passes as two
  secrets:
  [Push the regenerated lock as the iglootools GitHub App](#push-the-regenerated-lock-as-the-iglootools-github-app).
- Renovate keeps rebasing a branch the workflow has committed to because the
  base preset lists the commit's author, `github-actions[bot]`, in
  `gitIgnoredAuthors`. Committing as any other author freezes the branch: a
  stale update stays open and later updates queue behind it.

### Push the regenerated lock as the iglootools GitHub App

The caller passes the app's credentials from the organization secrets, by name
rather than with `secrets: inherit`:

```yaml
uses: iglootools/common/.github/workflows/reusable-renovate-mise-lock.yml@<sha> # v<version>
secrets:
  app-client-id: ${{ secrets.RENOVATE_LOCK_APP_CLIENT_ID }}
  app-private-key: ${{ secrets.RENOVATE_LOCK_APP_PRIVATE_KEY }}
```

**Why:** GitHub holds every pull_request run that a `GITHUB_TOKEN` push
triggers until someone approves it. Pushed with `GITHUB_TOKEN`, the regenerated
lock leaves the project's preflight in "action_required" on every Renovate pull
request. A push with an app's token starts it as usual.

**Checked by:** `lint-github-actions`, `lint-workflows`. **Not checked:**
outside the repository.

- `secrets: inherit` would hand the called workflow every secret the repository
  can read. Naming the two keeps it to what it uses.

- Without the secrets, the workflow falls back to `GITHUB_TOKEN` and warns in
  its run. The lock is still pushed, and preflight waits for approval.

- The organization sets this up once, as an organization owner:
  1. Create the app from the organization's Settings › Developer settings ›
     GitHub Apps › New GitHub App, with:

     | Field                                       | Value                                                     |
     | ------------------------------------------- | --------------------------------------------------------- |
     | GitHub App name                             | `iglootools-renovate-lock`                                |
     | Description                                 | Pushes the locks reusable-renovate-mise-lock.yml regenerates on Renovate branches. |
     | Homepage URL                                | `https://github.com/iglootools/common`                    |
     | Callback URL, Setup URL                     | empty                                                     |
     | Expire user authorization tokens            | left as it is: the app acts on no user's behalf           |
     | Request user authorization during installation | unchecked                                              |
     | Enable Device Flow                          | unchecked                                                 |
     | Webhook › Active                            | unchecked                                                 |
     | Repository permissions                      | Contents: Read and write. Metadata: Read-only is added by GitHub. Nothing else. |
     | Organization and account permissions        | none                                                      |
     | Subscribe to events                         | none                                                      |
     | Where can this GitHub App be installed?     | Only on this account                                      |

     The commits it pushes keep the `github-actions[bot]` author the workflow
     sets, so the app's name appears nowhere in a project.

  2. On the app's page, generate a private key, and note the client ID.

  3. Install it on the organization, for all repositories, so a new one is
     covered without another step. Installed on selected repositories
     instead, add each new one.

  4. Add two organization Actions secrets (Settings › Secrets and variables ›
     Actions), with repository access set to all repositories:
     `RENOVATE_LOCK_APP_CLIENT_ID`, the client ID, and
     `RENOVATE_LOCK_APP_PRIVATE_KEY`, the whole `.pem` file the key
     generated.

  5. Add the same two secrets to each private repository, network-infra
     today, as repository secrets. On GitHub's Free plan, which iglootools is
     on, organization secrets reach public repositories only.

  `iglootools repo github-settings apply -n` checks steps 3 to 5: the app
  installed on every repository, and both secrets reaching the repository
  ([repository.md](repository.md#apply-the-shared-github-settings-with-iglootools)).

- Contents alone cannot push a commit that changes a file under
  `.github/workflows/`, which needs Workflows: read and write. The workflow's
  commit holds only what Renovate did not write in the final form (the locks and
  dprint's formatting), so it has not needed it; a push rejected with "refusing
  to allow a GitHub App to create or update workflow" means it now does.

- Check it on the next Renovate pull request whose lock the workflow
  regenerated: the lock commit's preflight starts on its own, and the
  workflow's run shows no warning. A preflight in "action_required" means the
  app is not installed on the repository, or a secret is missing.

- Rotating the key is a new private key on the app's page, then updating
  `RENOVATE_LOCK_APP_PRIVATE_KEY`. Nothing in the projects changes.

### Submit a uv project's dependency graph through the shared workflow

Every project with a `uv.lock`, Python or not, calls the submission workflow
from `.github/workflows/uv-dependency-submission.yml`, a workflow of its own,
which the generator writes from its
[template](../../src/iglootools/standards/githubworkflows/templates/uv-dependency-submission.yml).

**Why:** GitHub's dependency graph does not parse `uv.lock`, so a uv project's
graph is empty, and Dependabot alerts and security updates, which run from it,
are silently off.

**Checked by:** `lint-github-actions`.

- `package-ecosystem: "uv"` in `dependabot.yml` does not fix this. It configures
  Dependabot updates, which read the manifest directly. With
  `open-pull-requests-limit: 0` it produces nothing, because security updates
  run through alerts.
- It runs third-party code with `contents: write`, the permission that pushes
  commits and moves tags, and no narrower scope reaches the snapshot API. The
  workflow's header lists GitHub's complete set of scopes.
- The safeguards are therefore structural, and the shared workflow applies them:
  an immutable SHA pin, `persist-credentials: false` on checkout, and no other
  step that could use the grant. Its own workflow means nothing else in the
  caller shares the token.
- **A project with a `uv.lock` but no Python package still needs it.** The lock
  holds the `iglootools` command and its dependencies, which run in every lint
  and in the publishing workflows.

### Re-inspect the submission action on every version bump

A Renovate pull request moving the `rmuir/uv-dependency-submission` pin in
`reusable-uv-dependency-submission.yml` is reviewed by reading the diff of the
action's own sources between the two commits.

**Why:** the bump swaps code that holds `contents: write` on every consuming
repository, so it is not a routine dependency update.

**Not checked:** judgement.

- Treat a new network call, a file write, an added dependency, or a change in
  how the token is passed as a reason to stop.
- The pin lives in common, so the review happens once.

### Call the shared release workflow

Python projects that release from conventional commits
([pypi-publishing.md](pypi-publishing.md#let-the-release-workflow-pick-the-bump-from-conventional-commits))
call it from `release.yml`, which the generator writes from its
[template](../../src/iglootools/standards/githubworkflows/templates/release.yml).

**Why:** the stub's name is what the publish and demo workflows listen for.

**Checked by:** `lint-workflows`.

- Keep the stub named `release`. `publish.yml` and `demo.yml` start on
  `workflow_run` of the caller's name, not the shared workflow's, for the reason
  [pypi-publishing.md](pypi-publishing.md#chain-publish-to-release-with-workflow_run-and-also-listen-for-v-tags)
  gives.
- Its concurrency group queues, as for any workflow that pushes a tag
  ([workflows.md](workflows.md#queue-runs-whose-partial-state-cannot-be-redone)).
- Pass its `dry-run` input from the caller's own `workflow_dispatch` input, as
  `dry-run: ${{ inputs.dry-run == true }}`
  ([workflows.md](workflows.md#offer-a-dry-run-on-every-workflow-that-cuts-a-release)):
  `gh workflow run release.yml -f dry-run=true` then writes the next version and
  changelog to the run summary and pushes nothing.

### Call the shared demo recorder

CLI projects with an asciinema demo ([cli-demo.md](cli-demo.md)) call it from
`demo.yml`, which the generator writes from its
[template](../../src/iglootools/standards/githubworkflows/templates/demo.yml).

**Why:** the recording steps and their release guards are the same in every CLI
project.

**Checked by:** `lint-workflows`.

- It runs `iglootools repo demo record` and uploads the cast as the
  `demo-recording` artifact. Its inputs and guards are in `reusable-demo.yml`.
- It records the release tag, never a branch head: pass
  `tag: ${{ inputs.tag || github.event.client_payload.tag }}` from a `tag` input
  on the caller's `workflow_dispatch`. It skips a `workflow_run` whose release
  failed or released nothing, and records the branch head for a dispatch with
  no tag, as
  [workflows.md › Build what a release triggers from its tag](workflows.md#build-what-a-release-triggers-from-its-tag)
  describes.
- `[tool.iglootools.demo] apt-packages` lists the system packages the session
  calls beyond mise's tools, `[]` for none. Set, it replaces the shared
  workflow's default, `pv`, which demo-magic needs, so keep `pv` in the list
  unless `mise.toml` pins it.

### Retry a failed scheduled run by its type of failure

A project names each scheduled workflow worth running again after a failure in
`[tool.iglootools.workflows.retry.<name>]`, `<name>` being the workflow's file
without `.yml`. `when` says which type of failure is retried. There are two so
far:

| `when` | Retries a run that failed | Use it for |
|---|---|---|
| `"no-runner"` | because GitHub had no runner free: none took any of the jobs that did not succeed | a workflow on runners GitHub is short of, such as Macs with Apple silicon |
| `"failed"` | for any reason, a lack of runner included | a workflow that fails for passing reasons outside the project, such as a service it calls |

nbkp retries its tests on macOS only when there was no Mac to run them on:

```toml
[tool.iglootools.workflows.retry.test-macos]
when = "no-runner"
```

The generator then writes the caller, `retry-scheduled-workflows.yml`, from its
[template](../../src/iglootools/standards/githubworkflows/templates/retry-scheduled-workflows.yml).
Every 3 hours it looks at the last scheduled run of each workflow, and starts
its failed jobs again when `when` covers the failure.

**Why:** a scheduled workflow's next turn is often a week away. Which failures
are worth another try depends on the type: one for lack of a runner says nothing
about the project, while running a failed test again can hide a flaky one.

**Checked by:** `lint-workflows`.

- **Prefer `"no-runner"`.** GitHub reports that failure as "The job was not
  acquired by Runner of type hosted even after multiple attempts". A failed
  test, a time limit, or an outage of GitHub that fails a job once it has a
  runner is another failure, which only `"failed"` retries.
- **`"failed"` needs a `max-retries`**, such as 2, so that a real failure is not
  repeated for days. `"no-runner"` takes one too, but is otherwise retried for
  as long as `days` allows.
- **Both give up after 3 days.** `days` changes that, up to 6.
- **A retry runs the commit the run was started on**, with that commit's
  workflow file: GitHub allows nothing else. For a fix merged since, start the
  workflow by hand.
- **A cancelled run is left alone**, and one GitHub never created is not seen:
  it drops some under load, and turns schedules off in a public repository after
  60 days without activity.
- **Each look takes a minute of a runner**, free in a public repository. In a
  private one, 8 a day come out of the plan's minutes.
- **`iglootools repo github-workflows retry-scheduled -n`** says what it would
  do, from a checkout.
- `lint-workflows` also fails for a table that names a workflow the project
  lacks, or one with no schedule.

### Keep publishing in the project

`publish.yml` and `publish-test.yml` stay the project's own files, written as
[pypi-publishing.md](pypi-publishing.md) describes, although they are
near-identical across projects.

**Why:** trusted publishing ties a PyPI project to a workflow file in the
publishing repository, and `pypa/gh-action-pypi-publish` does not support
running inside a reusable workflow.

**Not checked:** not written yet.
