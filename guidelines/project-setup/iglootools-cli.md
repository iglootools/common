# The `iglootools` Command Line

The build, documentation and check tools every iglootools project shares,
shipped as one command from this repository: `[tool.iglootools]`, the
`iglootools` pin, and the tasks that call it. Read it before adding or changing
either, or when fixing a bug in one of its commands. What each command does,
and the rules each applies, is
[iglootools-usage.md](../iglootools-usage.md#use-the-shared-command-instead-of-a-copied-script);
`iglootools repo checks list` lists a project's checks with the rules each
enforces, and the rules within `lint-setup` are in
[its table](#check-the-projects-setup-with-lint-setup); the settings are in
[the settings table](#configure-it-in-tooliglootools-only-where-the-defaults-do-not-fit).

<!-- toc -->
**On this page**

- [Install it as a dev dependency, pinned to a release](#install-it-as-a-dev-dependency-pinned-to-a-release)
- [Check that every pin on common agrees](#check-that-every-pin-on-common-agrees)
- [Call it from one-line mise tasks](#call-it-from-one-line-mise-tasks)
- [Check the project's setup with `lint-setup`](#check-the-projects-setup-with-lint-setup)
- [Configure it in `[tool.iglootools]`, only where the defaults do not fit](#configure-it-in-tooliglootools-only-where-the-defaults-do-not-fit)
- [Teach iglootools a project's difference instead of working around it](#teach-iglootools-a-projects-difference-instead-of-working-around-it)
- [Put a project's own development commands in `iglootools-<project>`](#put-a-projects-own-development-commands-in-iglootools-project)
  - [Set the package up as a uv workspace member](#set-the-package-up-as-a-uv-workspace-member)
  - [Import only `iglootools.api`](#import-only-iglootoolsapi)
- [Declare the project's own commands](#declare-the-projects-own-commands)
- [Clean up after development with `iglootools repo project clean`](#clean-up-after-development-with-iglootools-repo-project-clean)
- [Try a change from a local checkout before releasing it](#try-a-change-from-a-local-checkout-before-releasing-it)
<!-- tocstop -->

## Install it as a dev dependency, pinned to a release

In every project, with Python or without, add it to the dev dependency group,
pinned to the release tag:

```toml
[dependency-groups]
dev = [
  "iglootools @ git+https://github.com/iglootools/common@v<version>",
]
```

**Why:** `uv.lock` then pins the command and everything it depends on, and a
shared workflow can call it the same way in any project, as
`uv run --no-sync iglootools`. `repo docs cli` and `repo docs depgraph` need it
there too: they import the project's own package. Why projects without Python
have one as well is in
[ADR-004](../../docs/architecture-decision-record.md#adr-004--install-the-iglootools-command-through-uv-in-every-project-python-or-not).

**Checked by:** `lint-setup`.

- A project without Python has a `pyproject.toml` for the command alone: a
  `[project]` table with only `name`, `version = "0"` and `requires-python`,
  the dependency group, `package = false` under `[tool.uv]`, and a comment
  saying why the file is there. Its `mise.toml` sets uv up as
  [python-tooling.md › Mise and uv](python-tooling.md#mise-and-uv) describes.
  Commit `uv.lock`, and ignore `.venv/`, as `gitignore-entry` checks.
  alberta-hiking-resources'
  [pyproject.toml](https://github.com/iglootools/alberta-hiking-resources/blob/main/pyproject.toml)
  is a working example.
- `uv.lock` records the commit the tag resolved to. Move the pin, then
  `uv lock`, as for any dependency. The version is the plugin's: the tag that
  releases the plugin releases the tools.
- Renovate moves the pin along with the workflows and presets, through a custom
  manager in the shared `base` preset, since no built-in one moves a git
  reference; the shared lock regenerator then updates `uv.lock` on its branch.
  `iglootools workspace pins adopt` does the same at once.
- Never run it through uvx. uvx pins the release but resolves its dependencies
  again on each machine, so a project's checks can break with no change in the
  project.

## Check that every pin on common agrees

In every project that pins a release of common, run
`iglootools repo pins lint` as a `lint-common-pins` task, part of `lint`.
It finds every pin on common in the tracked files, spelled any way, and fails
when two name different releases, a SHA pin lacks its `# vX.Y.Z` comment, they
disagree with what `uv.lock` resolved, or `iglootools repo pins adopt` would
not move one.

**Why:** several files pin the same release, and `adopt` would leave behind a
pin written a new way, without anything failing. Why the check runs offline, and
the alternatives not pursued, are in
[ADR-001](../../docs/architecture-decision-record.md#adr-001--check-the-pins-on-common-offline-trusting-uvlock-and-iglootools_versions-name).

**Checked by:** `lint-common-pins`.

## Call it from one-line mise tasks

A project needs no mise task to use iglootools, and may have one as a shorthand
for a command its developers type often. Those of the checks are generated
([mise.md › Generate the mise tasks for the checks](mise.md#generate-the-mise-tasks-for-the-checks-where-the-project-wants-them)).
Make each one the project writes a single call too, named as
[mise.md](mise.md#name-tasks-by-family) describes and run through
`uv run --no-sync`
([python-tooling.md](python-tooling.md#invoke-tools-through-uv-run---no-sync-tool-in-mise-tasks-not-bare)):

```toml
[tasks.demo-upload-latest]
description = "Upload the latest demo recording from CI"
run = "uv run --no-sync iglootools repo demo upload"
```

**Why:** a task that calls one command needs no file under `mise-tasks/`, and
adds nothing that running the command itself would miss.

**Checked by:** `lint-setup`.

- Arguments after the task name reach the command:
  `mise run demo-upload-latest -- --dry-run`.

## Check the project's setup with `lint-setup`

The `lint-setup` check runs `iglootools repo setup lint` in every project, as
part of `lint`.

**Why:** the files these rules govern change rarely, so a broken rule goes
unseen: a lint left out of `lint` never runs, and a Python version out of step
checks the code against one version and runs it on another.

**Checked by:** `lint-setup`.

- It reads the files git tracks at the root and reports each finding with its
  rule:

  <!-- BEGIN RULES: generated by `iglootools common guidelines rule-tables`, do not edit by hand -->

  | Rule | Checks |
  |---|---|
  | `multi-line-task` | [Put a multi-line task body in a file task](mise.md#put-a-multi-line-task-body-in-a-file-task-under-mise-tasks) |
  | `bare-tool` | [Invoke tools through `uv run --no-sync`](python-tooling.md#invoke-tools-through-uv-run---no-sync-tool-in-mise-tasks-not-bare) |
  | `uv-interpreter` | [Pin uv to mise's interpreter by absolute path](python-tooling.md#pin-uv-to-mises-interpreter-by-absolute-path), where there is a `uv.lock` |
  | `deps-uv` | [Let `[deps.uv]` install the environment](python-tooling.md#let-depsuv-install-the-environment-and-mise-only-source-it), and [create `.venv` on `mise install`](python-tooling.md#create-venv-on-mise-install-with-a-postinstall-hook), where there is a `uv.lock` |
  | `install-tasks` | [Keep `install` and `reinstall` as tasks over `mise deps`](python-tooling.md#keep-install-and-reinstall-as-tasks-over-mise-deps) |
  | `pytest-xdist` | [Run test suites in parallel with pytest-xdist](python-tooling.md#run-test-suites-in-parallel-with-pytest-xdist): pytest-xdist is a dev dependency, an own task running pytest passes `-n`, and `addopts` does not; a suite sharing one expensive resource leaves `-n` off with an ignore comment saying which |
  | `pytest-open-resources` | [Fail the tests on a resource left open](python-tooling.md#fail-the-tests-on-a-resource-left-open): pytest's `filterwarnings` makes the warnings about one errors, which holds a part of [Open every resource in a `with` block](../coding/python.md#open-every-resource-in-a-with-block) |
  | `format-tools` | [Pin dprint and rumdl in mise](formatting.md#pin-dprint-and-rumdl-in-mise) |
  | `versioning` | [Build with hatchling and uv-dynamic-versioning](python-tooling.md#build-with-hatchling-and-uv-dynamic-versioning), [Guard against a `0.0.0` release](python-tooling.md#guard-against-a-000-release) and [Keep the version honest](python-tooling.md#keep-the-version-honest-in-editable-installs), all reported at the `build-backend` line |
  | `packaging` | [Tell hatchling what to package](python-tooling.md#tell-hatchling-what-to-package) |
  | `git-environment` | [Run the tests apart from the repository that starts them](python-tooling.md#run-the-tests-apart-from-the-repository-that-starts-them), where the code runs git |
  | `python-version` | [Name the version in the three places that pin it](python-tooling.md#name-the-version-in-the-three-places-that-pin-it), and ty's `python-version` where a project sets it |
  | `build-constraints` | [Pin the build backend explicitly](python-tooling.md#pin-the-build-backend-explicitly) |
  | `build-hashes` | [Check the published build's backend against hashes](python-tooling.md#check-the-published-builds-backend-against-hashes) |
  | `ty-config` | [Type-check with ty, every rule an error, tests included](python-tooling.md#type-check-with-ty-every-rule-an-error-tests-included), [Pin the venv for ty](ide.md#pin-the-venv-for-ty-in-tooltyenvironment), and no `[tool.pyright]` left |
  | `patching-ban`, `patching-fixture` | [Enforce the patching rule](python-tooling.md#enforce-the-patching-rule): ruff bans the patching APIs, the root `tests/conftest.py` fails the `monkeypatch` fixture, and no other `conftest.py` defines one |
  | `ruff-config` | [Lint and format with ruff](python-tooling.md#lint-and-format-with-ruff): `[tool.ruff.lint]` holds common's settings and ignores every rule ADR-003 lists |
  | `boundaries-config` | [Declare module boundaries as import-linter contracts](python-tooling.md#declare-module-boundaries-as-import-linter-contracts) |
  | `ignore-imports-reason` | [Give every `ignore_imports` entry its reason](python-tooling.md#give-every-ignore_imports-entry-its-reason) |
  | `gitignore-entry` | [List what every project ignores](repository.md#list-what-every-project-ignores-in-the-committed-gitignore), with [`.vscode/mise-tools/`](ide.md#never-let-hverlinmise-vscode-write-vscodesettingsjson) where `.vscode/settings.json` is committed, `.venv/` where there is a `uv.lock`, and `__pycache__/` in a Python project |
  | `dprint-config` | [Add dprint's plugins](formatting.md#add-dprints-plugins-with-dprint-config-add) and [exclude what a tool writes in its own style](formatting.md#exclude-from-dprint-what-a-tool-writes-in-its-own-style) |
  | `rumdl-config` | [Change rumdl's defaults only where they fail](formatting.md#change-rumdls-defaults-only-where-they-fail), and [leave generated documents to their generator](formatting.md#leave-generated-documents-to-their-generator) |
  | `mise-lockfile` | [`lockfile = true` where `mise.lock` is committed](mise.md#check-miselock-in-a-scratch-copy) |
  | `release-age` | [Hold mise's version resolution 14 days](mise.md#hold-mises-version-resolution-14-days-with-minimum_release_age) where there is a `mise.toml`, [uv's](python-tooling.md#hold-uvs-resolution-14-days-with-exclude-newer) where there is a `uv.lock`, and [pnpm's](pnpm.md#hold-pnpms-resolution-14-days-with-minimumreleaseage) where `pnpm-lock.yaml` is tracked |
  | `release-age-exception` | [an `exclude-newer-package` cutoff](python-tooling.md#hold-uvs-resolution-14-days-with-exclude-newer) 14 days old or more, which the hold no longer needs |
  | `image-digest` | [Pin every image by digest, with its tag in front](containers.md#pin-every-image-by-digest-with-its-tag-in-front), in every Dockerfile and the dev container |
  | `file-task` | [A file task is executable, and a shell one runs bash in strict mode](mise.md#put-a-multi-line-task-body-in-a-file-task-under-mise-tasks) |
  | `renovate-tool` | [Renovate is pinned in mise with `allow_builds = ["re2"]`](dependency-automation.md#validate-and-preview-the-config-with-renovate-itself), where `renovate.json` is tracked |
  | `renovate-preset` | [Extend the shared Renovate presets](dependency-automation.md#extend-the-shared-renovate-presets), pinned to a release |
  | `community-file` | [Inherit the code of conduct and security policy](repository.md#inherit-the-code-of-conduct-and-security-policy-from-the-organization) |
  | `demo-cast` | [Keep the cast out of git](cli-demo.md#keep-the-cast-out-of-git) |
  | `iglootools-pin` | [Install it as a dev dependency, pinned to a release](#install-it-as-a-dev-dependency-pinned-to-a-release) |
  | `formatter-recommended`, `extension-recommended` | [Recommend every extension a setting names](ide.md#commit-the-extension-set-to-vscodeextensionsjson) as a formatter, and every one the project's tools need |
  | `format-on-save` | [Format on save with the tools the tasks run](ide.md#format-on-save-with-the-tools-the-tasks-run) |
  | `devcontainer-extensions` | [The dev container installs exactly the recommended extensions](ide.md#install-the-recommended-extensions-in-the-dev-container) |
  | `mise-writes-settings` | [Never let `hverlin.mise-vscode` write `.vscode/settings.json`](ide.md#never-let-hverlinmise-vscode-write-vscodesettingsjson) |
  | `ty-extension` | [Recommend ty's extension, and turn Pylance off](ide.md#recommend-tys-extension-and-turn-pylance-off), in a Python project |
  | `devcontainer-settings` | [The dev container sets no VSCode settings of its own](ide.md#install-the-recommended-extensions-in-the-dev-container) |
  | `dependabot-uv` | [Every project with a `uv.lock` lists `uv` in `dependabot.yml`](dependency-automation.md#split-renovate-and-dependabot-by-job-not-by-ecosystem) |
  | `dependabot-version-updates` | [Every `dependabot.yml` entry keeps version updates off with `open-pull-requests-limit: 0`](dependency-automation.md#split-renovate-and-dependabot-by-job-not-by-ecosystem) |
  | `claude-plugin` | [Install ty-lsp](claude-code.md#install-ty-lsp-at-project-scope-wherever-there-is-python-never-at-user-scope), and not pyright-lsp, and [commit `.claude/settings.json`](claude-code.md#commit-claudesettingsjson-so-the-team-gets-the-plugins) |

  <!-- END RULES -->

- The Python rules apply to a Python project only, one whose `pyproject.toml`
  has a `[build-system]` or a uv workspace. Those about publishing
  (`versioning`, `packaging`, `build-hashes`) need the `[build-system]`. The
  rules of workflow files are `repo github-workflows lint`'s
  ([workflows.md](workflows.md#lint-every-workflow-with-arbitre-and-the-iglootools-rules)).

- Silence a finding in `mise.toml`, `pyproject.toml`, `.gitignore`,
  `.rumdl.toml`, a file task or a `conftest.py` with a `#` comment naming the
  rule and the reason, as for a workflow, at the end of the line it is reported
  at or alone on the line above (`//` in `dprint.json`, `.vscode/settings.json`
  and `devcontainer.json`):

  ```toml
  run = "ruff check ."  # iglootools: ignore=bare-tool <reason>
  ```

- **`iglootools repo setup lint --fix` makes every change with one right
  result**, keeping the files' comments, and says why it leaves each other
  finding. `--dry-run` shows the changes without making them. A silenced finding
  is not touched. Then run `iglootools repo checks lock` and
  `iglootools repo checks fmt`, and read the diff: a setting it corrects can
  bring findings of its own.

- `iglootools workspace setup lint` checks every project of the workspace, and
  takes the same options.

## Configure it in `[tool.iglootools]`, only where the defaults do not fit

Write a setting only where its default does not fit the project, under the
table its key starts with (`[tool.iglootools.docs]` for `docs.toc-exclude`):

```toml
[tool.iglootools.docs]
toc-exclude = ["marketing/**"]

[tool.iglootools.test.suites.unit]
paths = ["tests/"]
quick = true
```

**Why:** every default fits nbkp and photree, so most projects write nothing,
and a setting that restates a default hides the ones that matter.

**Checked by:** `lint-settings-table`.

These are every setting, each with the rule that says when to write it.
`<name>` is a name the project chooses, such as a test suite's:

<!-- BEGIN SETTINGS: generated by `iglootools common guidelines settings-table`, do not edit by hand -->

| Setting | Type | Default | What it changes | Rule |
|---|---|---|---|---|
| `package` | string | `[project] name`, as an import name | The package `repo docs cli`, `repo docs depgraph` and the dead-code check work on. | [Generate references from the code, and check them](../documentation/layout.md#generate-references-from-the-code-and-check-them) |
| `docs.cli-module` | string | `<package>.cli` | The module holding the Typer app `repo docs cli` documents. | [Generate references from the code, and check them](../documentation/layout.md#generate-references-from-the-code-and-check-them) |
| `docs.cli-name` | string | `[project] name` | The program name the CLI reference documents. | [Generate references from the code, and check them](../documentation/layout.md#generate-references-from-the-code-and-check-them) |
| `docs.cli-reference` | string | `docs/cli-reference.md` | Where `repo docs cli` writes the CLI reference. | [Generate references from the code, and check them](../documentation/layout.md#generate-references-from-the-code-and-check-them) |
| `docs.architecture` | string | `docs/architecture.md` | The document whose Module Overview `repo docs depgraph` regenerates. | [Generate references from the code, and check them](../documentation/layout.md#generate-references-from-the-code-and-check-them) |
| `docs.depgraph-exclude` | list of strings | none | Modules `repo docs depgraph` leaves out of the Module Overview. | [Generate references from the code, and check them](../documentation/layout.md#generate-references-from-the-code-and-check-them) |
| `docs.toc-exclude` | list of strings | none | Globs of the documents `repo docs toc` gives no table of contents. | [Give every document longer than two screens a generated table of contents](../documentation/layout.md#give-every-document-longer-than-two-screens-a-generated-table-of-contents) |
| `docs.lint-exclude` | list of strings | none | Globs of the documents `repo docs lint` leaves alone. | [Check the documents with `repo docs lint`](../documentation/layout.md#check-the-documents-with-repo-docs-lint) |
| `git.published` | list of strings | none | Globs of the files users read, which `lint-commits` fails a `docs:` commit for changing. | [Type a change users read as `feat:` or `fix:`, never `docs:`](../coding/git.md#type-a-change-users-read-as-feat-or-fix-never-docs) |
| `github.release-tag-prefixes` | list of strings | `["v"]` | The prefixes of the release tags the ruleset `repo github-settings apply` sets protects. | [Protect the default branch and release tags](repository.md#protect-the-default-branch-and-release-tags) |
| `python.dead-code-paths` | list of strings | the package, `tests` and `tools`, those that exist | What the dead-code check scans. | [Find unused code with deadcode](python-tooling.md#find-unused-code-with-deadcode) |
| `renovate.presets` | list of strings | none | The project's own Renovate presets, which `lint-renovate-presets` validates. | [Validate and preview the config with Renovate itself](dependency-automation.md#validate-and-preview-the-config-with-renovate-itself) |
| `test.suites.<name>.paths` | list of strings | pytest's own `testpaths` | What the suite runs. Without any suite, one, `pytest`, runs every test. | [Run the checks through iglootools](mise.md#run-the-checks-through-iglootools) |
| `test.suites.<name>.ignore` | list of strings | none | Paths under those the suite leaves out. | [Run the checks through iglootools](mise.md#run-the-checks-through-iglootools) |
| `test.suites.<name>.workers` | string | `auto` | pytest-xdist's `-n`; `0` runs the suite in one process. | [Run test suites in parallel with pytest-xdist](python-tooling.md#run-test-suites-in-parallel-with-pytest-xdist) |
| `test.suites.<name>.quick` | boolean | `false` | Whether `preflight-quick` runs the suite, not only `preflight`. | [Run the checks through iglootools](mise.md#run-the-checks-through-iglootools) |
| `test.suites.<name>.needs` | list of strings | none | What the suite needs beyond the toolchain, such as `docker`, checked before any test runs. | [Run the checks through iglootools](mise.md#run-the-checks-through-iglootools) |
| `test.suites.<name>.on-runtime` | boolean | `false` | Whether the suite runs against a test runtime, which pytest is then told with `--test-runtime`. | [Declare what the tests can run against as test runtimes](mise.md#declare-what-the-tests-can-run-against-as-test-runtimes) |
| `test.runtimes.<name>.needs` | list of strings | none | What a suite needs to run on this test runtime, as a suite's `needs`. An empty table declares a runtime that needs nothing more. | [Declare what the tests can run against as test runtimes](mise.md#declare-what-the-tests-can-run-against-as-test-runtimes) |
| `test.default-runtime` | string | none; required with `test.runtimes` | The test runtime to use when `--test-runtime` names none. | [Declare what the tests can run against as test runtimes](mise.md#declare-what-the-tests-can-run-against-as-test-runtimes) |
| `commands.<family>.<name>.run` | string | none; required | A command of the project's own, and when iglootools runs it: `<family>` is `lint`, `fmt`, `gen`, `lock`, `test`, `test-quick`, `preflight`, `demo` or `clean`. | [Declare the project's own commands](#declare-the-projects-own-commands) |
| `commands.<family>.<name>.description` | string | none; required | What that command does, for the lists of checks and tasks. | [Declare the project's own commands](#declare-the-projects-own-commands) |
| `workflows.hand-written` | list of strings | none | Workflows common generates that the project writes by hand, which `repo github-workflows generate` then leaves alone. | [Generate the callers, and never edit one by hand](shared-workflows.md#generate-the-callers-and-never-edit-one-by-hand) |
| `workflows.retry.<name>.when` | string | none; required | The type of failure retried in the workflow's scheduled runs: `no-runner`, when GitHub had no runner free, or `failed`, any failure. | [Retry a failed scheduled run by its type of failure](shared-workflows.md#retry-a-failed-scheduled-run-by-its-type-of-failure) |
| `workflows.retry.<name>.days` | integer | `3` | How many days after its first try such a run is still retried, 6 at most. | [Retry a failed scheduled run by its type of failure](shared-workflows.md#retry-a-failed-scheduled-run-by-its-type-of-failure) |
| `workflows.retry.<name>.max-retries` | integer | as many as `days` leaves time for; required with `when = "failed"` | How many times one run is retried, 50 at most. | [Retry a failed scheduled run by its type of failure](shared-workflows.md#retry-a-failed-scheduled-run-by-its-type-of-failure) |
| `demo.script` | string | `demo/demo.sh` | The script `repo demo record` runs; a project that tracks it gets `demo.yml`. | [Script the session; do not record it by hand](cli-demo.md#script-the-session-do-not-record-it-by-hand) |
| `demo.recording` | string | `demo/demo.cast` | Where `repo demo record` writes the cast. | [Record with `iglootools repo demo record`, with the tools pinned](cli-demo.md#record-with-iglootools-repo-demo-record-with-the-tools-pinned) |
| `demo.window-size` | string | `160x45` | The terminal size `repo demo record` records at. | [Record with `iglootools repo demo record`, with the tools pinned](cli-demo.md#record-with-iglootools-repo-demo-record-with-the-tools-pinned) |
| `demo.workflow` | string | `demo.yml` | The workflow whose newest successful run `repo demo upload` takes the cast from. | [Publish from a machine that can reach asciinema.org](cli-demo.md#publish-from-a-machine-that-can-reach-asciinemaorg) |
| `demo.artifact` | string | `demo-recording` | The artifact of that run holding the cast. | [Publish from a machine that can reach asciinema.org](cli-demo.md#publish-from-a-machine-that-can-reach-asciinemaorg) |
| `demo.cast` | string | `demo.cast` | The cast's file name in the artifact. | [Publish from a machine that can reach asciinema.org](cli-demo.md#publish-from-a-machine-that-can-reach-asciinemaorg) |
| `demo.readme` | string | `README.md` | The document whose embed `repo demo upload` points at the new recording. | [Embed the cast at the top of the README](cli-demo.md#embed-the-cast-at-the-top-of-the-readme) |
| `demo.apt-packages` | list of strings | the shared demo workflow's | The system packages the demo needs in CI, `[]` for none. | [Call the shared demo recorder](shared-workflows.md#call-the-shared-demo-recorder) |
| `links.paths` | list of strings | every Markdown file | Globs of the files the shared link checker checks. | [Call the shared link checker instead of copying it](shared-workflows.md#call-the-shared-link-checker-instead-of-copying-it) |

<!-- END SETTINGS -->

- **The table is generated** from `iglootools.project.declared`, by
  `iglootools common guidelines settings-table` in common, and
  `lint-settings-table` fails until it is regenerated. A key that list lacks
  fails every command and names the key, so a setting cannot be read without
  being listed here, and a typo is not silently ignored.
- A setting of a wrong type or value fails the command and names the key, rather
  than falling back to the default.
- `[tool.iglootools.workflows] hand-written`, `[tool.iglootools.demo]
  apt-packages` and `[tool.iglootools.links] paths` shape the generated
  workflows, as
  [shared-workflows.md › Generate the callers](shared-workflows.md#generate-the-callers-and-never-edit-one-by-hand)
  describes. `hand-written` is a documented exception, never a default.

## Teach iglootools a project's difference instead of working around it

When a project needs something a shared command does differently, change the
command in common so it handles the difference, rather than setting it by hand
in the project or copying the command's steps into it. In order of preference:

1. **Read the difference from the project**, where a fact already says it:
   whether the repository is private, the jobs a workflow has, whether a file
   exists. `repo github-settings apply` requires a `build` check only where
   `preflight.yml` has a `build` job.
2. **Otherwise add a setting under `[tool.iglootools]`**, its default the
   shared behaviour, so every other project writes nothing:
   `release-tag-prefixes`, which only common changes, to add `iglootools--v`.

**Why:** a difference set by hand is undone by the command's next run, or makes
the project skip the command altogether, and a copy of the steps drifts from the
command without anything failing.

**Not checked:** judgement.

- **Wait for the first project that differs.** A setting written before then
  guesses at its shape.
- **Fix the command in common**, then release and adopt it, as
  [workflow.md › Add to common before removing the projects' copies](../coding/workflow.md#add-to-common-before-removing-the-projects-copies)
  orders the steps.

## Put a project's own development commands in `iglootools-<project>`

A command that a project's developers run, such as a generator or the setup of
its test machines, goes in one of three places:

| Who needs it | Where |
|---|---|
| Several projects | `iglootools`, in common |
| One project | `iglootools-<project>`, a Python package in that project's `tools/iglootools-<project>/` |
| One project, and it is a few lines of shell | [a file task](mise.md#put-a-multi-line-task-body-in-a-file-task-under-mise-tasks) in `mise-tasks/` |

**Why:** a command that the project's own package declared would be installed
for its users, with the dependencies it needs. A long script in `mise-tasks/`,
or a Python file on its own, has no types, tests or `--help` to hold it.

**Not checked:** judgement.

- **Move a shell script to Python** once it has functions, keeps state between
  runs, or needs a test.
- **Move a command to common** once a second project needs it, as
  [workflow.md](../coding/workflow.md#add-to-common-before-removing-the-projects-copies)
  describes. What differs between them stays in each project:
  `configdocs` reads the project's own config models, and only writing the
  tables, and placing them in the document, is shared.
- **Declare the ones iglootools runs**, such as a generator or a lint, as
  [below](#declare-the-projects-own-commands). A person calls the others as
  `uv run iglootools-<project> …`, or through a mise task.
- **Name its commands as [cli.md › Commands](../coding/cli.md#commands) says**:
  a group per domain, such as `iglootools-nbkp docs config-reference`.
- **Say what each command is for** in the project's
  `docs/building-and-testing.md`, and link to this section for the reasons.

### Set the package up as a uv workspace member

`tools/iglootools-<project>/pyproject.toml` declares the command:

```toml
[project]
name = "iglootools-<project>"
version = "0"
description = "Development commands specific to <project>"
requires-python = ">=3.15,<3.16"
dependencies = []
classifiers = ["Private :: Do Not Upload"]

[project.scripts]
iglootools-<project> = "iglootools_<project>.cli:app"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

The project's own `pyproject.toml` installs it, and has every check read it:

```toml
[dependency-groups]
dev = ["iglootools-<project>"]

[tool.uv.workspace]
members = ["tools/*"]

[tool.uv.sources]
iglootools-<project> = { workspace = true }

[tool.ty.environment]
extra-paths = ["tools/iglootools-<project>"]

[tool.ty.src]
include = ["<package>", "tests", "tools"]

[tool.importlinter]
root_packages = ["<package>", "iglootools_<project>"]
```

**Why:** only `uv sync` in a checkout installs it, so no user gets it. A check
that does not know the folder passes without reading it.

**Not checked:** not written yet.

- **A project with no package of its own**, such as network-infra, keeps
  `package = false` and declares the workspace all the same: the Python checks
  then run on the member. It leaves `<package>` out of the lists above, and pins
  the member's build backend as
  [python-tooling.md](python-tooling.md#pin-the-build-backend-explicitly) says.
- **The project's package cannot import it**, as its users do not have it:
  `lint-python` fails
  ([python-tooling.md](python-tooling.md#import-only-what-the-published-package-declares)).
- **Put a fault in the new package** once, for each check, and see that the
  check fails.
- **Test it** in `tests/iglootools_<project>/`, like the rest of the code. It
  may import the project's `tests` package, as it only runs in a checkout.
- **`dependencies` stays empty** while the project's development dependencies
  already have what it imports.
- **nbkp's `tools/iglootools-nbkp/`** is a working example.

### Import only `iglootools.api`

A project's own commands and tests may import `iglootools.api`, and no other
module of `iglootools`:

| Name | What it is for |
|---|---|
| `regenerate_sections` | write generated sections into a document between their markers, or compare them with `--check`, with the messages and exit code of iglootools' own generators |
| `CHECK_OPTION` | the `--check` option of a command that calls `regenerate_sections`: `check: CHECK_OPTION = False` |
| `render_table` | write a Markdown table from its header and rows, escaping each `\|` that would split a cell |
| `disk_usage`, `format_size` | measure what a file or directory takes on the disk, and write a size in bytes |
| `marked`, `Mark` | start a line with the symbol of its outcome, as iglootools' own commands do |
| `worktrees` | list the checkouts of a repository |
| `load_settings`, `Settings`, `Suite`, `Runtime`, `ProjectError` | read `[tool.iglootools]` of a project |
| `say`, `warn` | print a line, to standard output or to standard error, without reading it as markup or wrapping it |

```python
from iglootools.api import regenerate_sections

regenerate_sections(
    Path("docs/config-reference.md"),
    {"CONFIGREF:VOLUMES": volumes_table()},
    name="config reference",
    command="iglootools-<project> docs config-reference",
    check=check,
)
```

**Why:** the other modules change in any release, without notice. These names
are an interface that a release of common keeps, like the command line.

**Not checked:** not written yet.

- **When something is missing, add it to `iglootools.api`** with its test,
  rather than importing the module behind it.
- **The markers** are those of
  [layout.md](../documentation/layout.md#generate-references-from-the-code-and-check-them).
  A marker that is missing or repeated is an error, and nothing is written.

## Declare the project's own commands

What only one project lints, generates, tests or deletes, iglootools runs beside
its own checks. Declare the command itself, by the family it joins and a name:

```toml
[tool.iglootools.commands.gen.configdocs]
run = "iglootools-<project> docs config-reference"
description = "Regenerate the config reference tables in docs/config-reference.md"

[tool.iglootools.commands.preflight.build]
run = "pnpm build"
description = "Build the site, where a page that fails is a broken page"
```

**Why:** iglootools can then build, check and clean every project without
knowing the name of a single mise task. A task is a shorthand for a person,
which a project may rename or go without.

**Not checked:** not written yet.

| Family | When `iglootools` runs the command |
|---|---|
| `lint` | after its own lints, in `repo checks lint` and both preflights |
| `fmt` | after its own formatters, in `repo checks fmt` |
| `gen` | after its own generators, in `repo checks gen`; with `--check`, as the lint of the same name |
| `lock` | after the locks it regenerates, in `repo checks lock` |
| `test`, `test-quick` | after the suites, in `repo checks test` and `preflight`; those of `test-quick` in `preflight --quick` too |
| `preflight` | last, in the full `preflight` only |
| `demo` | before the recording, in [`repo demo record`](cli-demo.md#record-with-iglootools-repo-demo-record-with-the-tools-pinned), which one that fails stops |
| `clean` | in [`clean --computer`](#clean-up-after-development-with-iglootools-repo-project-clean) |

- **`run` is one command, not a line of shell**: a program and its arguments,
  run from the project's root. `iglootools-<project>` runs in the project's
  environment, as installed. Any other program is one mise puts on `PATH`.
- **A `gen` command takes `--check`**, with which it writes nothing and fails
  when its output is out of date, as `CHECK_OPTION` of
  [`iglootools.api`](#import-only-iglootoolsapi) declares it. The lint comes
  with it, so declare none.
- **The name is what `repo checks lint <name>` takes**, so it differs from the
  checks iglootools has. `iglootools repo checks lint --list` shows them.
- **A command must not run a family command itself**: the checks would run
  again, so it fails instead.
- **The generated mise tasks include them**, as `configdocs` and
  `lint-configdocs`, in a project that has those tasks
  ([mise.md](mise.md#run-the-checks-through-iglootools)).

## Clean up after development with `iglootools repo project clean`

`iglootools repo project clean` deletes what comes back by itself in this
checkout: build artifacts, the caches of the tools, bytecode, and the
directories that only bytecode keeps. `--computer` covers the project's other
worktrees too, and what the project left on the computer, such as virtual
machines and container images. Only the project knows about those, so it
declares a command that deletes them:

```toml
[tool.iglootools.commands.clean.computer]
run = "iglootools-<project> clean"
description = "Delete the virtual machines and images of the tests"
```

`iglootools workspace project clean` does the same in every project of the
workspace, with the same options.

**Why:** nothing else removes these, and each takes knowing that it exists and
which command deletes it. nbkp's took about 48 GB after
two days of work.

**Not checked:** judgement.

`iglootools repo project clean --computer` runs the command without asking
first, and passes it `--dry-run` when it was given that. So the command:

- **Never asks**: what it deletes can be created again, and `--dry-run` is there
  to look first.
- **Takes `--dry-run`**, and either way lists what it deletes, with the space
  that frees.
- **Leaves alone whatever is running.** Every checkout and worktree on the
  computer shares it, so it may be another test run's. Say what was left, and
  how to stop it.
- **Deletes only what is the project's**, by name, or by label for what has no
  name, such as untagged container images. Never prune everything unused, nor a
  cache that other projects share.
- **Fetches the tools it needs** itself, such as through `mise exec`, as few
  machines have them all.

## Try a change from a local checkout before releasing it

Fix a tool in a checkout of this repository next to the project, and run the
project's command against it:

```bash
uv run --no-sync --with-editable ../common iglootools repo docs depgraph --check
```

Never point the dependency at a path or a branch in `pyproject.toml` to try a
change.

**Why:** a path or branch dependency edits the lock, and a commit that forgets
to undo it ships a dependency on a developer's directory.

**Checked by:** `lint-setup`. **Not checked:** process.

- `--with-editable` layers the checkout over the project's environment for that
  one command, ahead of the pinned version. `pyproject.toml`, `uv.lock` and
  `.venv` stay on the pin, and the next plain `mise run` is back on it.
- Once the fix is released, move the project's pin.
