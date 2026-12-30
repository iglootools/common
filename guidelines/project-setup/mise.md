# Mise Guidelines

How an iglootools project, whatever its language, uses
[mise](https://mise.jdx.dev/): `mise.toml`'s tasks, `mise-tasks/`, `mise.lock`
and shell scripts. Read it before adding or renaming a task, writing a file task
or a shell script, or changing how `mise.lock` is checked. Python projects add
uv and `[deps.uv]` as [python-tooling.md](python-tooling.md#mise-and-uv)
describes, and how CI installs mise is in [workflows.md](workflows.md).

<!-- toc -->
**On this page**

- [Run the checks through iglootools](#run-the-checks-through-iglootools)
- [Generate the mise tasks for the checks, where the project wants them](#generate-the-mise-tasks-for-the-checks-where-the-project-wants-them)
- [Declare what the tests can run against as test runtimes](#declare-what-the-tests-can-run-against-as-test-runtimes)
- [Name tasks by family](#name-tasks-by-family)
- [Regenerate every lock with the `lock` tasks](#regenerate-every-lock-with-the-lock-tasks)
- [Generate the task reference from the task descriptions](#generate-the-task-reference-from-the-task-descriptions)
- [Give each workflow job one `ci-*` task](#give-each-workflow-job-one-ci--task)
- [Put a multi-line task body in a file task under `mise-tasks/`](#put-a-multi-line-task-body-in-a-file-task-under-mise-tasks)
- [Lint every shell script with shellcheck](#lint-every-shell-script-with-shellcheck)
- [Check `mise.lock` in a scratch copy](#check-miselock-in-a-scratch-copy)
- [Hold mise's version resolution 14 days with `minimum_release_age`](#hold-mises-version-resolution-14-days-with-minimum_release_age)
- [Rationale](#rationale)
  - [Put a multi-line task body in a file task under `mise-tasks/`](#put-a-multi-line-task-body-in-a-file-task-under-mise-tasks-1)
  - [Check `mise.lock` in a scratch copy](#check-miselock-in-a-scratch-copy-1)
<!-- tocstop -->

## Run the checks through iglootools

Every lint, formatter, generator, lock and test that iglootools knows is a check
of `iglootools repo lint|fmt|gen|lock|test`, and `iglootools repo preflight`
runs the lints and the tests. CI, the workspace commands and the release
adoption all call these commands, never a mise task:

```bash
uv run --no-sync iglootools repo preflight --quick   # before a commit
uv run --no-sync iglootools repo lint types          # one check
```

**Why:** a check is then written once and runs the same way in every project,
and a fix or a new check reaches a project with the release it adopts. However a
run starts, each check runs once.

**Not checked:** judgement.

- **Which checks apply follows from the project's files**: the Python checks
  where pyproject.toml has a `[build-system]` or a uv workspace, `boundaries`
  where it configures import-linter, a lint and a lock per lock file, `eslint`,
  `typecheck` and a `pnpm` test where `package.json` has those scripts,
  `clidocs` and `depgraph` where their documents exist.
  `iglootools repo lint --list` (or `fmt`, `gen`, `lock`, `test`) lists them.
  `iglootools repo checks` lists every family's, with the guideline sections
  each one enforces and the tracked files it reads, then the tracked files none
  reads.

- **What a check would take as a flag is a setting** under `[tool.iglootools]`
  in pyproject.toml, which the command reads itself, so `iglootools docs toc`
  run by hand skips the same files as the task. Every setting is listed in
  [iglootools-cli.md](iglootools-cli.md#configure-it-in-tooliglootools-only-where-the-defaults-do-not-fit):

  ```toml
  [tool.iglootools.docs]
  toc-exclude = ["marketing/**"]        # docs toc
  lint-exclude = ["content/**"]         # docs lint

  [tool.iglootools.git]
  published = ["content/**"]            # repo lint-commits

  [tool.iglootools.python]
  dead-code-paths = ["nbkp", "tests"]   # default: the package, tests, tools

  [tool.iglootools.renovate]
  presets = ["renovate/base.json"]      # validated beside renovate.json
  ```

- **Test suites are settings too.** Without any, one suite, `pytest`, runs every
  test. With them, `repo test <name>` runs one, and `preflight --quick` runs
  those marked `quick`; a suite's `needs` is checked with the rest, before any
  test runs:

  ```toml
  [tool.iglootools.test.suites.unit]
  paths = ["tests/"]
  ignore = ["tests/integration_docker/"]
  quick = true

  [tool.iglootools.test.suites.integration-docker]
  paths = ["tests/integration_docker/"]
  needs = ["docker"]
  ```

- **What only one project does joins a family as a command**, declared under
  `[tool.iglootools.commands]`
  ([iglootools-cli.md](iglootools-cli.md#declare-the-projects-own-commands)).
  Writing a mise task named `lint-…` runs nothing in `lint`.

- **Each run checks the toolchain once**: git, mise, the tools `mise.toml` pins
  and the dependencies `mise deps` installs, plus a suite's `needs`, naming what
  is missing or stale and its fix before anything fails on it. The `lock`
  checks need only git and mise: a new lock is how a stale environment is fixed.

- **Every check runs, and the failures are listed at the end**, each with the
  command that fixes it when one does; `--fail-fast` stops at the first.
  `--dry-run` says what would run and what it needs.

- **`iglootools workspace lint|fmt|gen|lock|test [check]`** runs the
  family, or one check, in every project, each through the iglootools release it
  pins.

## Generate the mise tasks for the checks, where the project wants them

A project that wants a short name for each check has them generated, as aliases
of the commands, between markers in `mise.toml`, by
`iglootools repo mise-tasks`:

```toml
# BEGIN IGLOOTOOLS TASKS: generated by `iglootools repo mise-tasks`, do not edit by hand

[tasks.preflight]
description = "Run every lint and every test (what CI runs)"
run = "uv run --no-sync iglootools repo preflight"

[tasks.lint-types]
description = "Type-check the Python with ty"
run = "uv run --no-sync iglootools repo lint types"

# END IGLOOTOOLS TASKS
```

**Why:** `mise run lint-types` is shorter to type, and `mise tasks` lists what
there is. Nothing depends on them: a project without the block builds, checks,
releases and adopts a release all the same.

**Checked by:** `lint-mise-tasks`.

- **Running the command once opts in**: it adds the block at the end of a
  `mise.toml` that has none. From then on `gen` regenerates it, adopting a
  release updates it, and `lint-mise-tasks` fails while it is out of date, as
  after adding a test suite or a lock file, or changing
  `[tool.iglootools.commands]`. Deleting the block opts out.
- It removes the hand-written tasks the generated ones replace, with the comment
  above each.

## Declare what the tests can run against as test runtimes

Where the same tests can run against several things, such as containers with and
without systemd, or a virtual machine, name each one a test runtime in
pyproject.toml, and mark the suites that need one:

```toml
[tool.iglootools.test]
default-runtime = "docker"

[tool.iglootools.test.runtimes.docker]
needs = ["docker"]

[tool.iglootools.test.runtimes.machine]

[tool.iglootools.test.suites.e2e]
paths = ["tests/e2e/"]
on-runtime = true
```

`--test-runtime` then selects one, for the preflight or for some suites. mise
passes it on, so no task is needed for each runtime:

```bash
mise run preflight                               # on docker, the default
mise run preflight --test-runtime machine
mise run test-e2e --test-runtime machine
```

**Why:** the task's name says what runs, and the option says against what. An
environment variable would hide the choice, and one with a typo, or left set in
the shell, would change what a run covers without a word.

**Not checked:** judgement.

- **The names are the project's**, in lower case with dashes. iglootools knows
  none, and refuses one the project does not declare, naming those it does.
- **pytest is told with the same option**, `--test-runtime <name>`, in the
  suites marked `on-runtime` only. The project's `tests/conftest.py` defines it
  in `pytest_addoption`, and its fixtures start what it names.
- **A runtime's `needs` are checked before any test runs**, with the suite's: a
  run on `machine` above does not ask for Docker.
- **Naming a runtime when no selected suite runs on one is an error**, as in
  `preflight --quick --test-runtime machine` when no quick suite does.
- **On CI, one `ci-*` task takes the runtime as an argument**, and a job matrix
  gives it.

## Name tasks by family

The generated tasks are named by family, so the name says whether a task writes.
Name the project's own the same way:

| Family | What it does | Examples |
|---|---|---|
| a writer, named for what it writes | rewrites files | `fmt`, `toc`, `clidocs`, `depgraph`, `configdocs` |
| `lock`, `lock-*` | regenerates the lock files | `lock`, `lock-mise`, `lock-uv`, `lock-pnpm` |
| `lint-*` | fails without writing anything | `lint-ruff`, `lint-types`, `lint-fmt`, `lint-toc`, `lint-lock-uv` |
| `test`, `test-*` | runs tests | `test`, `test-unit`, `test-integration` |
| `preflight`, `preflight-quick` | everything to run before a push | — |
| `ci-*` | one per workflow job | `ci-preflight`, `ci-build` |
| a report, named for what it shows | prints, and neither writes nor fails on what it finds | `renovate-dry-run`, `depgraph-mermaid` |

**Why:** a person then finds the same task under the same name in every project.
Nothing in iglootools depends on a task's name, or on there being one.

**Not checked:** judgement.

- **Anything that fails without writing is a lint**: a linter, the type checker,
  import contracts, unused code, a formatter run as a check (`lint-fmt-ruff`),
  and a check that a generated or locked file is up to date (`lint-toc`,
  `lint-lock-uv`). No task ends in `-check`.
- **A check of build output belongs to the build**, not to `lint`, which runs
  without one: `build-verify`, which reads the wheel `build` wrote, runs in
  `ci-build` after `build`.
- **A family name runs the family**, and a prefix two checks share runs both:
  `lint-fmt` runs `lint-fmt-ruff` and `lint-fmt-dprint`, `lint-lock` every
  `lint-lock-*`, `test-integration` every `test-integration-*` suite.
- **A lint's description names its fix** when a writer has one:
  ``"… (fix with `mise run toc`)"``.
- **`preflight` runs every lint and every test**, and is what CI runs.
  `preflight-quick` runs every lint and only the quick suites, leaving out those
  that need Docker, a real filesystem or the network. Where every test is quick,
  the two run the same thing, and `preflight-quick` still exists, so the command
  works in every project.
- **There is no `check`, `check-all` or `format` task.**

## Regenerate every lock with the `lock` tasks

`mise run lock` regenerates every lock file the project has, `mise.lock` first,
and `lock-mise`, `lock-uv`, `lock-build` and `lock-pnpm` one each; `lint-lock`
checks them.

**Why:** each lock can go wrong in a way its bare tool does not guard against.
Through these commands, a lock regenerated by hand is the one the shared
Renovate lock regenerator would make on CI.

**Checked by:** `lint-lock-pnpm`.

| Lock file | Regenerated by | Checked by | Guard |
|---|---|---|---|
| `mise.lock` | `iglootools repo lock mise` | `iglootools mise lock-check` | runs without `MISE_PYTHON_VERSION`, which `mise lock` would lock in place of the pin; lists the `.mise/locks/` it wrote, to commit with it |
| `uv.lock` | `iglootools repo lock uv` | `uv lock --check` | locks on mise's Python with downloads off, and runs uv by path, so mise's `[deps]` auto-sync installs nothing |
| `build-constraints.txt` | `iglootools repo lock build` | `iglootools repo lock-build-check`, against a scratch copy | compiles `build-constraint-dependencies` with `--generate-hashes` and `--universal`, on mise's Python, as for `uv.lock` |
| `pnpm-lock.yaml` | `iglootools repo lock pnpm` | `pnpm install --lockfile-only --frozen-lockfile` | writes the lock alone (`--lockfile-only`), installing nothing |

- `mise.lock` goes first: a uv or Python bump is then locked before `uv.lock`,
  which is resolved on that Python.
- To pass arguments to the tool, run its command:
  `uv run --no-sync iglootools repo lock-uv --upgrade-package typer`.

## Generate the task reference from the task descriptions

Where `docs/building-and-testing.md` lists the project's mise tasks, give every
task a `description`, and generate its table of tasks from them with
[`iglootools docs tasks`](../iglootools-usage.md); `lint-taskdocs` checks it.

**Why:** a task list written by hand drifts as soon as a task is added or
renamed. Generated, it leaves `mise.toml` as the one place a task is described.

**Checked by:** `lint-taskdocs`.

- The table goes between the markers, under a `## Task reference` heading:

  ```markdown
  <!-- BEGIN TASKS: generated by `iglootools docs tasks`, do not edit by hand -->
  <!-- END TASKS -->
  ```

  The prose around it explains what a table cannot: which task to run when, and
  what the families mean.

- It lists the tasks the project defines, in `mise.toml` and `mise-tasks/`.
  Hidden tasks are left out, and so are the tasks of the global config, of a
  parent directory's config and of `mise.local.toml`.

- `taskdocs` fails on a task with no description: a file task gives it with
  `#MISE description="..."`.

- `mise run gen` regenerates it with everything else that is generated, after
  `mise-tasks`.

## Give each workflow job one `ci-*` task

Each workflow job runs one `ci-*` task, which chains the project's ordinary
tasks and adds no logic of its own: `ci-preflight` (`install`, `preflight`),
`ci-build` (`install`, `build`, `build-verify`), or several jobs that split
`preflight` when its parts are slow enough to run side by side.

**Why:** a workflow job is then a single `mise run`, and CI runs exactly what a
developer can run.

**Checked by:** `lint-github-actions`, `lint-setup`. **Not checked:** judgement.

- **`ci-preflight` does not build**: the build and `build-verify`, which reads
  what it wrote, are `ci-build`'s. A project that builds a package also runs
  `ci-build` on every pull request, as a `build` job in `preflight.yml`
  ([workflows.md](workflows.md#name-each-job-after-the-task-it-runs-without-ci-)),
  so each one proves the package builds and passes `build-verify`.
- **A project whose build is itself a check**, such as a static site that fails
  to build on a broken page, runs the build in `preflight`, and says so in a
  comment.

## Put a multi-line task body in a file task under `mise-tasks/`

A `run =` value in `mise.toml` is one command. When a task body needs a second
line (another command, a variable, a conditional, a loop), move it into an
executable file under `mise-tasks/`, which mise turns into a task named after
the file. `mise-tasks/lint-links`:

```bash
#!/usr/bin/env bash
#MISE description="Build the site and check its links offline"
#MISE depends=["install"]
set -euo pipefail

pnpm build
lychee --offline 'dist/**/*.html'
```

**Why:** a script inside a TOML string is opaque to shellcheck and the editor,
and runs under POSIX `sh`, where a syntax error does not reliably fail the
task. [Rationale](#put-a-multi-line-task-body-in-a-file-task-under-mise-tasks-1)

**Checked by:** `lint-setup`.

- **Name the file after the task.** A subdirectory namespaces it:
  `mise-tasks/ci/preflight` is the task `ci:preflight`. It runs from the project
  root, as an inline task does.
- **Put the metadata in comments**, with the fields of a `[tasks.*]` table:
  `#MISE description="..."`, `#MISE depends=["build"]`, and `sources`,
  `outputs`, `dir`, `env` and `alias` likewise. Arguments go in `#USAGE`
  comments (`#USAGE arg "<name>"`) and arrive as `$usage_name`. mise reads any
  comment line starting with `MISE` or `USAGE`, with or without a space after
  the `#`, so a comment that wraps onto a line beginning with a variable such as
  `MISE_TRUSTED_CONFIG_PATHS` makes every run warn `invalid usage spec`. Rewrap
  it.
- **Commit the file as executable** (mode `100755`). mise silently ignores one
  that is not: the task vanishes from `mise tasks ls`, and `mise run` reports it
  does not exist, with no hint why.
- **Start with `#!/usr/bin/env bash` and `set -euo pipefail`.** Without
  `pipefail` a failure early in a pipeline is ignored, and without `-u` a
  misspelled variable expands to nothing.
- **Write for bash 3.2.** On macOS `/usr/bin/env bash` finds the system bash,
  3.2, unless something else is earlier on `PATH`, so `mapfile`, associative
  arrays or `${var,,}` work in CI and fail on a developer's machine. Under
  `set -u`, bash before 4.4 also rejects `"${array[@]}"` on an empty array.
  shellcheck does not catch these.
- **A task that only calls a script is the script.** Move `./scripts/<name>.sh`
  to `mise-tasks/<name>` rather than keeping a one-line task that runs it. Keep
  `scripts/` for programs that are not tasks.
- **Composition stays in `mise.toml`.** A task that only chains others, through
  `depends` or `run = [{ task = "..." }]`, is not a script: the `ci-*` tasks
  stay inline.

## Lint every shell script with shellcheck

Pin [shellcheck](https://www.shellcheck.net/) in `[tools]`; the `lint-shell`
check runs [`iglootools shell lint`](../iglootools-usage.md) in every project:

```toml
[tools]
shellcheck = "<version>"
```

**Why:** a shell script otherwise fails at runtime on what shellcheck reports in
a second.

**Checked by:** `lint-shell`.

- It lints every tracked `.sh` or `.bash` file, and every file whose shebang
  runs `sh` or `bash`, which is how it finds the file tasks.

- **Run shellcheck at its default severity**, style findings included. Fix a
  finding, or disable it on the line it concerns with the reason beside it:

  ```bash
  # shellcheck disable=SC2034  # kept for the GIF conversion below, commented out for now
  GIF="$SCRIPT_DIR/demo.gif"
  ```

  A directive placed before a script's first command covers the whole file, so
  keep it next to the line it concerns. Do not disable a check project-wide in a
  `.shellcheckrc`: a broad disable hides the next instance along with this one.

- **Point shellcheck at what a script sources.** The command passes
  `--external-sources`, so a variable set for a sourced file, such as
  demo-magic's `TYPE_SPEED`, counts as used. A source path built from the
  script's directory needs a directive:

  ```bash
  # shellcheck source-path=SCRIPTDIR source=demo-magic.sh
  source "$SCRIPT_DIR/demo-magic.sh"
  ```

- **Mark vendored and generated scripts in `.gitattributes`**, with
  `linguist-vendored` or `linguist-generated`, and the command skips them. A
  copied third-party script is not the project's to restyle, and a generated one
  is fixed in its generator. GitHub reads the same attributes to leave them out
  of diffs and language statistics:

  ```gitattributes
  demo/demo-magic.sh linguist-vendored
  ```

## Check `mise.lock` in a scratch copy

Check `mise.lock` with [`iglootools mise lock-check`](../iglootools-usage.md),
which the `lint-lock-mise` check runs, and never hand-roll the check.

**Why:** mise has no read-only check, so the command regenerates the lockfile in
a scratch copy and compares. Each of its guards comes from a real failure, and
none is guessable. [Rationale](#check-miselock-in-a-scratch-copy-1)

**Checked by:** `lint-lock-mise`, `lint-setup`.

- **Set `lockfile = true` in `[settings]`** in every project that commits
  `mise.lock`, so mise records per-platform checksums and URLs for every tool,
  and a fresh clone or runner installs the exact artifacts the project was
  verified against.
- It compares the staged files: stage `mise.toml` and `mise.lock` before
  running it.

## Hold mise's version resolution 14 days with `minimum_release_age`

```toml
[settings]
minimum_release_age = "14d"
```

**Why:** `mise use <tool>@latest` and `mise upgrade` otherwise take a release
published a minute ago, which Renovate's hold would have kept out, as
[security.md › Hold every update](../cross-cutting-concerns/security.md#hold-every-update-until-its-release-is-14-days-old)
asks.

**Checked by:** `lint-setup`.

- It holds what mise resolves: `latest`, a prefix such as `node@26`, and the
  transitive dependencies of an `npm:` or `pypi:` tool. An exact pin and
  `mise.lock` are not filtered, so Renovate's bumps go through unchanged.
- **Take one release early** with the tool's own
  `minimum_release_age = "0s"` option in `[tools]`, with a comment naming the
  reason and the date the release turns 14 days old, then remove it on that
  date.

## Rationale

### Put a multi-line task body in a file task under `mise-tasks/`

shellcheck cannot lint a shell script inside a TOML string, the editor cannot
highlight it, and it runs under POSIX `sh`, with no `pipefail` and no `<(...)`.
A file gets a shebang and `set -euo pipefail`, can be linted and run directly,
and has room for comments.

### Check `mise.lock` in a scratch copy

| Guard | Why |
|---|---|
| regenerates in a scratch directory | `mise lock` always writes. Undoing it with `git checkout mise.lock` discards the regenerated file the error message just said to commit |
| reads both files from the index (`git show :<file>`) | with `lockfile = true`, any tool-resolving command rewrites `mise.lock`, updating the version stanza and dropping the per-platform checksums it can no longer vouch for, which is exactly what makes `mise install --locked` fail on a fresh runner. The working copy is not a stable reference |
| removes `MISE_PYTHON_VERSION` | `mise lock` honours it, so an interpreter selected through the environment would be locked in place of the committed pin |
| treats a failing `mise lock` as an error | treated as "no difference", the check would pass in the very situation it exists to catch |
