# Python Tooling Guidelines

How a Python project is built, how its environment is created, and which tools
check it: `pyproject.toml`, the Python settings in `mise.toml` (`[deps.uv]`, the
`python` and `uv` pins, `UV_*`), `uv.lock` and a test `conftest.py`. Read it
before changing any of them, or the Python version. The language itself is in
[python.md](../coding/python.md), the editor in [ide.md](ide.md), and task
naming in [mise.md](mise.md#name-tasks-by-family).

A Python project is one that builds a package from Python code it tracks: its
own, declared by a `[build-system]` in its `pyproject.toml`, or a member of its
uv workspace, such as
[its development commands](iglootools-cli.md#put-a-projects-own-development-commands-in-iglootools-project).
A project with only the second publishes nothing, so
`pypi-publishing.md` and, under [Build and Packaging](#build-and-packaging),
everything but
[Pin the build backend explicitly](#pin-the-build-backend-explicitly) do not
apply to it.

A project whose only Python is the `pyproject.toml` that installs the
`iglootools` command is not one. These guidelines do not apply to it, and it
needs no exception to leave them out: `coding/python.md`, `pypi-publishing.md`,
everything in this file but [Mise and uv](#mise-and-uv), and
[ide.md › Pin the venv for ty](ide.md#pin-the-venv-for-ty-in-tooltyenvironment).
[claude-code.md's ty-lsp rule](claude-code.md#install-ty-lsp-at-project-scope-wherever-there-is-python-never-at-user-scope)
applies to it all the same.

<!-- toc -->
**On this page**

- [Target the latest stable Python, unless others install the package](#target-the-latest-stable-python-unless-others-install-the-package)
  - [Name the version in the three places that pin it](#name-the-version-in-the-three-places-that-pin-it)
  - [Move to a new Python release](#move-to-a-new-python-release)
  - [When a dependency lags](#when-a-dependency-lags)
- [Build and Packaging](#build-and-packaging)
  - [Build with hatchling and uv-dynamic-versioning](#build-with-hatchling-and-uv-dynamic-versioning)
  - [Pin the build backend explicitly](#pin-the-build-backend-explicitly)
  - [Check the published build's backend against hashes](#check-the-published-builds-backend-against-hashes)
  - [Guard against a `0.0.0` release](#guard-against-a-000-release)
  - [Tell hatchling what to package](#tell-hatchling-what-to-package)
  - [Keep the version honest in editable installs](#keep-the-version-honest-in-editable-installs)
- [Mise and uv](#mise-and-uv)
  - [Pin uv to mise's interpreter by absolute path](#pin-uv-to-mises-interpreter-by-absolute-path)
  - [Let `[deps.uv]` install the environment, and mise only source it](#let-depsuv-install-the-environment-and-mise-only-source-it)
  - [Create `.venv` on `mise install` with a `postinstall` hook](#create-venv-on-mise-install-with-a-postinstall-hook)
  - [Assert the lock in CI with `UV_LOCKED=1` and in `lint` with `uv lock --check`](#assert-the-lock-in-ci-with-uv_locked1-and-in-lint-with-uv-lock---check)
  - [Hold uv's resolution 14 days with `exclude-newer`](#hold-uvs-resolution-14-days-with-exclude-newer)
  - [Invoke tools through `uv run --no-sync <tool>` in mise tasks, not bare](#invoke-tools-through-uv-run---no-sync-tool-in-mise-tasks-not-bare)
  - [Add and remove dependencies with `uv add` and `uv remove`, then run `fmt`](#add-and-remove-dependencies-with-uv-add-and-uv-remove-then-run-fmt)
  - [Keep `install` and `reinstall` as tasks over `mise deps`](#keep-install-and-reinstall-as-tasks-over-mise-deps)
- [Code Quality Tools](#code-quality-tools)
  - [Lint and format with ruff](#lint-and-format-with-ruff)
  - [Type-check with ty, every rule an error, tests included](#type-check-with-ty-every-rule-an-error-tests-included)
  - [Declare module boundaries as import-linter contracts](#declare-module-boundaries-as-import-linter-contracts)
  - [Start from the standard contracts for the CLI and the core](#start-from-the-standard-contracts-for-the-cli-and-the-core)
  - [Prefer contracts whose coverage follows the code](#prefer-contracts-whose-coverage-follows-the-code)
  - [Give every `ignore_imports` entry its reason](#give-every-ignore_imports-entry-its-reason)
  - [Import only what the published package declares](#import-only-what-the-published-package-declares)
  - [Find unused code with deadcode](#find-unused-code-with-deadcode)
  - [Check what ruff cannot with `repo checks lint python`](#check-what-ruff-cannot-with-repo-checks-lint-python)
- [Tests](#tests)
  - [Run test suites in parallel with pytest-xdist](#run-test-suites-in-parallel-with-pytest-xdist)
  - [Fail the tests on a resource left open](#fail-the-tests-on-a-resource-left-open)
  - [Enforce the patching rule](#enforce-the-patching-rule)
  - [Run the tests apart from the repository that starts them](#run-the-tests-apart-from-the-repository-that-starts-them)
- [Rationale](#rationale)
  - [Target the latest stable Python, unless others install the package](#target-the-latest-stable-python-unless-others-install-the-package-1)
  - [Pin the build backend explicitly](#pin-the-build-backend-explicitly-1)
  - [Guard against a `0.0.0` release](#guard-against-a-000-release-1)
  - [Let `[deps.uv]` install the environment, and mise only source it](#let-depsuv-install-the-environment-and-mise-only-source-it-1)
  - [Invoke tools through `uv run --no-sync <tool>` in mise tasks, not bare](#invoke-tools-through-uv-run---no-sync-tool-in-mise-tasks-not-bare-1)
  - [Prefer contracts whose coverage follows the code](#prefer-contracts-whose-coverage-follows-the-code-1)
<!-- tocstop -->

## Target the latest stable Python, unless others install the package

How far back a project supports Python depends on who installs it:

- **An application**, a CLI installed with `uv tool`, `pipx` or `uvx`, or a
  site or service, targets one version: the latest stable CPython release, the
  one `[tools] python` in `mise.toml` pins. The minimum supported version, the
  version developed on and the version CI tests are the same.
- **A library**, a package installed into other projects' environments,
  supports a range: from the oldest Python its consumers run to the latest. For
  one used only by iglootools projects, such as common's `iglootools`, the
  floor is the oldest Python those projects pin. It is developed and tested on
  the latest, like an application, while ruff and ty check it against the
  floor.

**Why:** an older floor puts every newer feature off-limits, and has CI test a
version nobody develops on. An application's users can get a current interpreter
in one step, while a library runs on its consumers' interpreter.
[Rationale](#target-the-latest-stable-python-unless-others-install-the-package-1)

- CI takes its interpreter from `mise.toml`, as a developer machine does, with
  no version matrix.
- There is no compatibility check (`vermin`). An application has nothing that
  can be too new. A library's ruff and ty targets catch most uses of newer
  syntax and standard-library APIs. A behaviour that differs on the floor shows
  up in the CI of the consumer that runs it.
- Raise a library's floor when its last consumer on that version moves, and
  say so in a comment next to `requires-python`.
- A dependency without wheels for the latest release holds the project back as
  [When a dependency lags](#when-a-dependency-lags) describes.

### Name the version in the three places that pin it

Three settings name the floor `F` and the latest `L`. In an application they
are the same version, and all three move together, in one change; in a library,
the settings that name the same version move together:

| Setting | Where | Value |
|---|---|---|
| `[tools] python` | `mise.toml` | the latest, as the exact patch release `3.L.Y`; CI installs it from here |
| `requires-python` | `pyproject.toml` | `>=3.F,<3.(L+1)` |
| ruff `target-version` | `pyproject.toml` | the floor, `py3F` |

**Why:** settings that disagree check the code against one version and run it on
another. The upper bound keeps the package off a Python nobody has tested, so
raise it deliberately, with the others.

**Checked by:** `lint-setup`.

- ty reads the floor from `requires-python`, so it needs no setting of its own.
  A `python-version` under `[tool.ty.environment]` is a fourth place to keep in
  step: leave it out.

### Move to a new Python release

Move once every dependency publishes wheels for the new version. After raising
`requires-python`, relock with `uv lock --upgrade` and ask for wheels
explicitly:

```bash
uv sync --no-build --dry-run
```

**Why:** `uv lock` accepts a release that has only an sdist, and a developer
machine with a compiler builds it silently, so the gap shows up later as a
failed install on a user's machine.

**Not checked:** process.

- `--upgrade`, because an older locked release often predates the new wheels.
- The dry run names every package that would be built from source. A pure-Python
  package whose sdist builds without a compiler, such as PyYAML falling back
  from its C extension, is acceptable. Anything that needs a C, C++ or Rust
  toolchain is not.
- Then:
  1. Move all three settings, relock (`uv lock`, `mise lock`), and run
     `iglootools repo checks preflight`. A library moves only the latest,
     `[tools] python` and the upper bound of `requires-python`; its floor moves
     with its last consumer.
  2. Run `ruff check --fix`: with the new `target-version`, its `UP` rules
     rewrite the idioms the new version makes redundant.
  3. Adopt the release's new features where they remove a workaround or make
     the code simpler, not everywhere they could apply.

### When a dependency lags

A dependency that publishes no wheels for the latest release holds the project
back. Stay on the newest version that dependency supports, and record it as a
[documented exception](../applying-the-guidelines.md#documented-exceptions): a
comment next to `requires-python` naming the dependency and the condition that
retires it, usually "move when it publishes wheels for 3.x". Do not build the
dependency from source to get ahead of it.

**Why:** every user would then need the toolchain to build it.

**Not checked:** judgement.

## Build and Packaging

### Build with hatchling and uv-dynamic-versioning

Build with `uv`, `hatchling` as the backend and
[`uv-dynamic-versioning`](https://github.com/ninoseki/uv-dynamic-versioning) for
versions derived from git tags. Commit `uv.lock`.

```toml
[build-system]
requires = ["hatchling", "uv-dynamic-versioning"]
build-backend = "hatchling.build"

[tool.hatch.version]
source = "uv-dynamic-versioning"
```

**Why:** `uv`'s own `uv_build` backend cannot derive a version from a VCS
([astral-sh/uv#14561](https://github.com/astral-sh/uv/issues/14561)), and
`hatch-vcs` uses a different dev-version format.

**Checked by:** `lint-setup`.

- Versions come from `dunamai`: `0.6.1` on a tagged commit,
  `0.6.1.post6.dev0+2a99beb` off one.

### Pin the build backend explicitly

Pin the whole build closure in `[tool.uv] build-constraint-dependencies`,
including `dunamai`, which computes the version. Leave `[build-system].requires`
unpinned, so the two never contradict each other.

**Why:** `uv.lock` does not resolve PEP 517 build dependencies, so without the
constraints `uv build` resolves them fresh from PyPI on a cold cache.
[Rationale](#pin-the-build-backend-explicitly-1)

**Checked by:** `lint-lock-build`, `lint-setup`.

- Regenerate the list with:

  ```bash
  printf '%s\n' hatchling uv-dynamic-versioning \
    | uv pip compile - --no-annotate --no-header --quiet
  ```

- No built-in Renovate manager reads `build-constraint-dependencies`. The shared
  `python` preset ([renovate/python.json](../../renovate/python.json)) carries
  the custom manager that does: extend it
  ([dependency-automation.md](dependency-automation.md#extend-the-shared-renovate-presets))
  rather than copying it.

- `uv.lock` records the constraints in its `[manifest]`, and Renovate relocks
  only for what its built-in managers extracted. A bump from the custom manager
  therefore leaves `uv.lock` stale, and CI fails under `UV_LOCKED=1`. A project
  with these pins calls the
  [shared lock regenerator](shared-workflows.md#call-the-shared-lock-regenerator-on-renovate-branches),
  which runs `uv lock` on Renovate branches.

### Check the published build's backend against hashes

Commit `build-constraints.txt`, the constraints above with the hash of every
file each one publishes, written by `iglootools repo checks lock build`.
`iglootools repo python build` then runs `uv build --require-hashes` against it,
so the backend that builds the published package is installed only if its bytes
match.

**Why:** a version pin names whatever PyPI serves under it, and the backend runs
with the publishing job's permissions. `uv.lock` records no hash for a build
dependency, and `build-constraint-dependencies` takes none, so without the file
nothing checks the backend's content, as
[security.md › Pin every dependency to its content](../cross-cutting-concerns/security.md#pin-every-dependency-to-its-content-and-have-ci-assert-the-pin)
asks.

**Checked by:** `lint-setup`.

- `build-constraint-dependencies` stays the one place a constraint is written,
  and the file is its lock: `lint-lock-build` fails when the two disagree, and
  the
  [shared lock regenerator](shared-workflows.md#call-the-shared-lock-regenerator-on-renovate-branches)
  rewrites the file on Renovate's branches.
- The editable install `uv sync` makes is still checked by version only: uv
  reads hashes for build dependencies from a constraints file, which `uv sync`
  does not take.

### Guard against a `0.0.0` release

Set `[tool.uv-dynamic-versioning] fallback-version`, and build with
`iglootools repo python build`, which fails when the wheel it built carries that
version:

```toml
[tool.uv-dynamic-versioning]
fallback-version = "0.0.0"
```

**Why:** Renovate runs `uv lock --upgrade-package` with no git context, so
without a fallback every such PR fails. With one, a build with no git history
succeeds as `0.0.0`, nothing else in the publish path catches it, and PyPI
never accepts a version twice. [Rationale](#guard-against-a-000-release-1)

**Checked by:** `lint-setup`.

### Tell hatchling what to package

Set `[tool.hatch.build.targets.wheel] packages` and
`[tool.hatch.build.targets.sdist] only-include` explicitly, and exclude
`.DS_Store` from both:

```toml
[tool.hatch.build]
exclude = [".DS_Store"]
```

**Why:** hatchling's sdist includes every file the VCS does not ignore,
shipping `tests/`, `docs/`, `.github/` and the lockfiles. Its wheel is inferred
from a `<NAME>/__init__.py` heuristic, and when the heuristic misses the wheel
is silently empty rather than an error.

**Checked by:** `lint-setup`.

- hatchling reads only `.gitignore`, so a file ignored only locally is
  published: see
  [repository.md › the committed `.gitignore`](repository.md#list-what-every-project-ignores-in-the-committed-gitignore).
  The `.DS_Store` exclusion is a guard that keeps the published artifact
  independent of ignore-file hygiene.
- When changing build backend, prove parity: diff the wheel payload and the
  sdist file list against the previous toolchain's at the same tag, and install
  the wheel and exercise anything read through `importlib.resources` or
  `Path(__file__).parent`, which a file-list diff does not cover.

### Keep the version honest in editable installs

Add git to uv's cache keys, keeping the `pyproject.toml` entry:

```toml
[tool.uv]
cache-keys = [{ file = "pyproject.toml" }, { git = { commit = true, tags = true } }]
```

**Why:** code that reads its own version through `importlib.metadata` gets what
was frozen into `.dist-info` at install time, which goes stale on the next
commit.

**Checked by:** `lint-setup`.

- The setting replaces the default `[{ file = "pyproject.toml" }]` rather than
  extending it, hence the explicit file entry.
- `[deps.uv]` hashes only `uv.lock` and `pyproject.toml`, so a plain commit
  fires no automatic sync, and the version stays stale until something forces
  one.
- An uncommitted tree reports the last commit's version: `dunamai`'s default
  format carries no dirty marker.

## Mise and uv

Common's [mise.toml](../../mise.toml) is a working example of these settings.

These apply to every iglootools project, with Python or without, since each
installs the `iglootools` command through uv
([iglootools-cli.md](iglootools-cli.md#install-it-as-a-dev-dependency-pinned-to-a-release)).
The exception is
[Keep `install` and `reinstall` as tasks over `mise deps`](#keep-install-and-reinstall-as-tasks-over-mise-deps),
which is for Python projects: a project without Python has an `install` task
only if it installs something of its own, such as its pnpm dependencies. The
rest of this file is for Python projects only.

### Pin uv to mise's interpreter by absolute path

Set `UV_PYTHON` to `{{ tools.python.path }}`, with
`UV_PYTHON_DOWNLOADS = "never"` and `UV_PYTHON_PREFERENCE = "only-system"`.

**Why:** mise documents that a bare version number does not guarantee uv uses
the interpreter mise manages. uv may build the venv on a system Python of the
same version, and a raised `[tools] python` pin stops recreating `.venv`,
since the old interpreter still satisfies `requires-python`.

**Checked by:** `lint-setup`.

### Let `[deps.uv]` install the environment, and mise only source it

Set `python.uv_venv_auto = "source"` in `[settings]`, not `"create|source"`,
and not `_.python.venv` in `[env]`. Enable `[deps.uv]` with `auto = true`, and
`experimental = true` in the committed `mise.toml`.

**Why:** with `[deps.uv]` enabled, creating the venv is the deps provider's job,
and the two collide when both try.
[Rationale](#let-depsuv-install-the-environment-and-mise-only-source-it-1)

**Checked by:** `lint-setup`.

- `_.python.venv` is for projects that do not use uv: a separate code path, so
  `uv_venv_auto` replaces it rather than adding to it.
- `auto = true` runs `uv sync` before any `mise run`, gated on a hash of
  `uv.lock` and `pyproject.toml` and on `.venv` existing. Without it, every task
  needs a manual `install` first or runs against a stale environment.
- `experimental = true` in the file, not in each developer's
  `MISE_EXPERIMENTAL`: otherwise a fresh clone behaves differently from CI, and
  dependencies do not install with no error naming the cause.
- The built-in command is a bare `uv sync`. Set `run = "uv sync --all-extras"`
  only in a project with extras. Overriding `run` keeps the source hashing and
  the `.venv` tracking.
- `mise install` alone does not create `.venv`; the `postinstall` hook
  [below](#create-venv-on-mise-install-with-a-postinstall-hook) makes it.

### Create `.venv` on `mise install` with a `postinstall` hook

```toml
[hooks]
postinstall = "mise deps install"
```

**Why:** an editor picks the project's interpreter when the window opens. On a
fresh clone `mise install` installs the tools and stops, and `[deps.uv]` creates
`.venv` only before a `mise run` or `mise exec`, so the Python extension finds
no environment, warns, and settles on another interpreter.

**Checked by:** `lint-setup`.

- The hook runs after every `mise install`, including the one the mise VSCode
  extension offers when a tool is missing, and `[deps.uv]` skips the sync when
  `uv.lock`, `pyproject.toml` and `.venv` are unchanged.
- It is for every project with a `uv.lock`, as `[deps.uv]` is.

### Assert the lock in CI with `UV_LOCKED=1` and in `lint` with `uv lock --check`

Set `UV_LOCKED: 1` in the environment of every CI job that syncs, and give the
project a `lint-lock-uv` task running `uv lock --check`.

**Why:** otherwise the runner silently re-resolves a stale lockfile, and CI
tests something nobody committed.

**Checked by:** `lint-github-actions`, `lint-lock-uv`.

- The two ask different questions: `uv lock --check` whether `uv.lock` is
  consistent with `pyproject.toml`, `UV_LOCKED` whether a sync would change it.
- Prefer the environment variable to a `--locked` flag, so the `[deps.uv]`
  command stays identical locally and in CI and only the strictness differs.
- The `mise.lock` counterpart, `lint-lock-mise`, is in
  [mise.md](mise.md#check-miselock-in-a-scratch-copy).

### Hold uv's resolution 14 days with `exclude-newer`

```toml
[tool.uv]
exclude-newer = "14 days"
```

**Why:** `uv add`, `uv lock --upgrade` and a raised lower bound otherwise take a
release published a minute ago, which Renovate's hold would have kept out, as
[security.md › Hold every update](../cross-cutting-concerns/security.md#hold-every-update-until-its-release-is-14-days-old)
asks.

**Checked by:** `lint-setup`.

- `uv.lock` records the span, not a date, so the lock stays valid as days pass
  and `uv lock --check` keeps passing.

- **Take one release early** with a cutoff for that package alone, an RFC 3339
  time in UTC just after its upload, and a comment naming the reason and the
  date it turns 14 days old. Remove the entry on that date, when `lint-setup`
  starts reporting it (`release-age-exception`):

  ```toml
  # - typer 0.29.5, uploaded 2026-12-18, which the CLI is tested with: on 2027-01-02.
  exclude-newer-package = { typer = "2026-12-19T00:00:00Z" }
  ```

  A plain date is read in the local time zone, so the lock would differ between
  contributors; `false` would lift the hold on every later release too.

- **A security update from Dependabot** for a release younger than 14 days
  fails to lock: add the exception on its branch, as above.

- A lower bound in `dependencies` is raised only to a release the hold lets
  through, or with an exception: a bound on a younger release fails every
  project that locks against it.

### Invoke tools through `uv run --no-sync <tool>` in mise tasks, not bare

Write `run = "uv run --no-sync ruff check ."`, not `run = "ruff check ."`.
Scripts, non-interactive runs and anything an agent runs do the same:
`uv run --no-sync <tool>` for a tool in the project's environment, and
`mise exec -- <tool>` for a tool mise installs. The project's contributor docs
give these commands.

**Why:** mise does not remove a foreign `.venv/bin` already on `PATH`, so in a
shell where another project's virtualenv is active a bare `ruff` silently runs
that project's copy.
[Rationale](#invoke-tools-through-uv-run---no-sync-tool-in-mise-tasks-not-bare-1)

**Checked by:** `lint-setup`.

- In an interactive shell where mise is activated, a person may call the tools
  by name (`ruff`, `dprint`), as long as no other project's virtualenv is active
  there.
- `uv run` resolves the environment from the project root and ignores `PATH`.
  `--no-sync` leaves installing to `[deps.uv]` alone.
- Tools mise itself installs, such as dprint and rumdl, are on mise's `PATH`
  and in no virtualenv, so their tasks run them bare.

### Add and remove dependencies with `uv add` and `uv remove`, then run `fmt`

Use `uv add` and `uv remove`, which update `pyproject.toml` and `uv.lock`
together, and run `iglootools repo checks fmt` before committing.

**Why:** both write `pyproject.toml` in uv's style, which `lint-fmt` rejects.

**Not checked:** process.

- `mise deps add` does not support uv: its ecosystems are npm, yarn, pnpm, bun,
  deno, aube, dart and flutter.

### Keep `install` and `reinstall` as tasks over `mise deps`

Where a project has an `install` task, it runs `mise deps install uv`, not
`uv sync`. `reinstall` runs
`iglootools repo python reinstall`, which deletes `.venv` and runs
`mise deps install uv --force`.

```toml
[tasks.reinstall]
description = "Delete .venv and reinstall dependencies from scratch"
run = "uv run --no-sync iglootools repo python reinstall"
```

**Why:** `mise deps` is experimental, and reverting to a plain `uv sync` stays a
one-line change. `reinstall` covers the one case the hashing cannot see: a venv
changed by hand with `uv pip install`.

**Checked by:** `lint-setup`.

- `uv sync` is exact by default, and `UV_PYTHON` picks up a raised
  `[tools] python`, so neither needs `reinstall`.
- `build` and `clean` are `iglootools repo python build` and
  `iglootools repo project clean`, so no Python task needs a file under
  `mise-tasks/`.
- The generated-document tasks (`clidocs`, `depgraph`, `configdocs`) are in
  [layout.md](../documentation/layout.md#generate-references-from-the-code-and-check-them).

## Code Quality Tools

Each tool runs as a check of `iglootools repo checks lint` and
`repo checks fmt`, so `repo checks preflight` and CI run it:

| Tool | Checks | `iglootools repo` |
|---|---|---|
| ruff | lint and format | `lint ruff`, `lint fmt-ruff`, `fmt ruff` |
| ty | types | `lint types` |
| import-linter | module boundaries | `lint boundaries` |
| deadcode | code nothing uses | `lint dead-code` |

The other files are formatted as [formatting.md](formatting.md) describes.

### Lint and format with ruff

Configure ruff in `pyproject.toml` with `target-version` as
[Name the version](#name-the-version-in-the-three-places-that-pin-it) gives it,
`select = ["ALL"]`, and `ignore` holding only the rules
[ADR-003](../../docs/architecture-decision-record.md#adr-003--enable-every-ruff-rule-except-those-our-conventions-are-against)
lists: the rules a convention is against, or that fight the formatter. Copy
common's `[tool.ruff.lint]` block, including its `INP001` exemption for
`tmp-refactoring/`, where a
[refactoring's script](../coding/git.md#commit-the-script-behind-a-scripted-change-then-remove-it)
is a standalone file. A project may ignore more rules.

**Why:** a rule that is on rejects the mistake when it is made
([general.md](../coding/general.md#enforce-with-a-tool-what-a-tool-can-check)),
and an ignore list with reasons shows each exception was chosen.

**Checked by:** `lint-fmt-ruff`, `lint-ruff`, `lint-setup`.

- **Ignore a rule for a project's own exception as narrowly as the exception
  reaches**, saying why: a `# noqa: <rule>` on the line, a `per-file-ignores`
  entry, or, for an exception the whole project shares such as photree's naive
  EXIF times, an `ignore` entry under `DTZ001`. An optional extra's in-function
  import carries `# noqa: PLC0415`.
- **A rule a convention is against goes into ADR-003**, with its reason, and
  into every project's `ignore`.
- **A ruff upgrade turns on new rules.** Fix their findings in the upgrade's
  pull request, or add the rule to ADR-003.

### Type-check with ty, every rule an error, tests included

Add `ty` to the dev dependency group and run it as `lint-types`
(`uv run --no-sync ty check`, with no paths), configured under `[tool.ty]`:

```toml
[tool.ty.environment]
python = ".venv"                              # ide.md › Pin the venv for ty

[tool.ty.src]
include = ["src", "tests"]                    # every directory of Python: package, tests, scripts

[tool.ty.rules]
all = "error"

[tool.ty.analysis]
respect-type-ignore-comments = false

[tool.ty.terminal]
error-on-warning = true
```

**Why:** the same configuration then serves the CLI, CI, the editor and Claude
Code's language server, and checks the same files in each. Every rule on turns
on what ty leaves off by default: `Any` reaching a typed return or assignment
(`unsound-return`, `unsound-assignment`), a bare `list` or `dict`
(`missing-type-argument`), a truthiness test that mistakes `""` or `0` for
`None` (`truthiness-test-of-none-union`), a name that may be unbound, an
override without `@override`, and a suppression no longer needed
(`unused-ignore-comment`). Tests are code too; left unchecked, they drift from
the signatures they call.
[ADR-009](../../docs/architecture-decision-record.md#adr-009--type-check-with-ty-every-rule-an-error-instead-of-pyright)
records why ty replaced pyright.

**Checked by:** `lint-setup`, `lint-types`.

- **ty does not check that a `match` covers every case.** It reports only a
  function that can then return nothing (`invalid-implicit-return`). A `match`
  on an enum or a union that handles every case ends in
  `case _ as unreachable: assert_never(unreachable)`, which ty checks. One that
  handles only some ends in `case _: pass`, with a comment saying where the
  other cases go, so the fall-through is visible.
- **Declare an attribute's type where its class sets it**
  (`self.kind: ErrorKind = kind`). ty reads an undeclared attribute as
  possibly `Unknown`, so a `match` on it is not exhaustive and its uses go
  unchecked.
- **Missing annotations are ruff's to report** (`ANN`), as
  [python.md](../coding/python.md#annotate-every-function-including-its-return-type)
  asks, and so is a `_private` attribute used from outside its class
  (`SLF001`). Nothing reports a `_private` function imported from another
  module.
- **Suppress one line, never a rule project-wide:** `# ty: ignore[<rule>]`
  with its reason, as
  [applying-the-guidelines.md › Write each departure where a reader will hit it](../applying-the-guidelines.md#write-each-departure-and-its-reason-where-a-reader-will-hit-it)
  asks. The usual reason is a dependency that leaves something unannotated.
  `unused-ignore-comment` fails on a suppression that is no longer needed, so
  none outlives its reason. `# type: ignore` counts for nothing, so there is one
  syntax to read and to clean up.
- **Give an empty container its type** (`found: list[Reference] = []`), and
  test a public function rather than a `_private` one: make the function public
  when a test needs it.
- **Convert what comes in untyped** (JSON, a regex group, an HTTP response) to
  the declared type where it enters, with `str(...)`, `int(...)` or a `cast` to
  a `TypedDict`, so `Any` stops there.
- ty takes the Python version from `requires-python`'s floor, as
  [Name the version](#name-the-version-in-the-three-places-that-pin-it)
  describes.
- `[tool.ty.environment] python` is in
  [ide.md](ide.md#pin-the-venv-for-ty-in-tooltyenvironment). A flat layout,
  with the package at the root, includes the package's directory instead of
  `src`; a directory of scripts imported by name goes into `extra-paths` there
  too.
- `iglootools repo pins adopt` moves a project still on pyright to these
  settings.

### Declare module boundaries as import-linter contracts

Add `import-linter>=2.15,<3.0` to the dev dependency group, declare the
contracts under `[tool.importlinter]`, and run them as `lint-boundaries`
(`uv run --no-sync lint-imports`). What the contracts mean is in
[python.md › Module Boundaries](../coding/python.md#module-boundaries).

```toml
# Module boundaries, enforced by `iglootools repo checks lint boundaries` (part of `lint`).
# The rationale for each rule is in docs/architecture.md#layering.
[tool.importlinter]
root_package = "<pkg>"
include_external_packages = true   # lets a contract name rich and typer
```

**Why:** a boundary no check enforces erodes one convenient import at a time.

**Checked by:** `lint-boundaries`, `lint-setup`.

- `lint-boundaries` runs only where `[tool.importlinter]` is configured, so
  `lint-setup` fails a Python project that leaves the table out or incomplete
  (`boundaries-config`).
- The comment above the table names the task and the architecture section that
  explains the rules. Update it when either is renamed: nothing fails when it
  points at something that no longer exists.
- The task is `lint-boundaries`, not `lint-imports`, which is easily mistaken
  for the tool's command.
- import-linter reads every import, including those inside functions, so a rule
  such as "the ML stack is imported lazily" is not a contract. Test it as
  [python.md › Import at module level](../coding/python.md#import-at-module-level-and-defer-with-lazy-import)
  describes.

### Start from the standard contracts for the CLI and the core

Declare these contracts, which hold the
[layers](../coding/cli.md#split-a-command-into-its-cli-a-handler-and-the-core),
then add the project's own, such as the order of its domain packages:

```toml
[[tool.importlinter.contracts]]
name = "Core modules and handlers do not depend on presentation"
type = "forbidden"
source_modules = ["<pkg>.*"]
forbidden_modules = ["rich", "typer", "<pkg>.cli", "<pkg>.*.cli", "<pkg>.<cli helpers>"]
ignore_imports = [
  # The presentation layers themselves.
  "<pkg>.cli -> **", "<pkg>.cli.** -> **",
  "<pkg>.*.cli -> **", "<pkg>.*.cli.** -> **",
  "<pkg>.<cli helpers>.** -> **",
  # Output modules render with Rich.
  "<pkg>.**.output -> rich", "<pkg>.**.output.** -> rich",
]

[[tool.importlinter.contracts]]
name = "Only presentation code imports output modules"
type = "protected"
protected_modules = ["<pkg>.**.output"]
allowed_importers = ["<pkg>.cli", "<pkg>.*.cli", "<pkg>.<cli helpers>", "<pkg>.**.output"]

[[tool.importlinter.contracts]]
name = "Only the root app imports a CLI sub-app"
type = "protected"
protected_modules = ["<pkg>.*.cli"]
allowed_importers = ["<pkg>.cli"]

[[tool.importlinter.contracts]]
name = "CLI sub-apps do not import each other"
type = "independence"
modules = ["<pkg>.*.cli"]
```

Add a test that imports every core module in a fresh interpreter and asserts
that neither `rich` nor `typer` is loaded, as nbkp's
`tests/test_core_imports.py` does.

**Why:** the forbidden contract skips a source and a target that overlap, so it
misses a core module importing its own `cli/` or `output`; the protected
contracts and the test catch what it cannot.

**Not checked:** judgement.

- `<cli helpers>` is the package the CLI's shared helpers live in, such as
  `cliwiring`.
- **A top-level `<pkg>/output.py`** is not matched by `<pkg>.**.output`: add
  `"<pkg>.output"` to the protected modules and to the allowed importers.
- **CLI code that several sub-apps share**, or a group's CLI built from other
  groups' commands (iglootools' `repo` and `workspace`), is listed in
  `allowed_importers` of "Only the root app imports a CLI sub-app", with a
  comment saying why, and the independence contract leaves those modules out.
- **Drop an `ignore_imports` line that matches no import in the package**:
  `unmatched_ignore_imports_alerting` fails the check on it.
- The core-imports test only sees Rich and Typer. Output modules that return
  markup as plain strings, without importing Rich, are caught only by the
  protected contract.

### Prefer contracts whose coverage follows the code

Choose the contract type that covers a new module without editing a list:

| Type | Use it for | Coverage of a new module |
|---|---|---|
| `layers` | the top-level ordering of packages, highest first; `\|` separates siblings that must not import each other | automatic: a layer is a whole package |
| `protected` | "only X may import Y", such as only CLI modules importing `typer` | automatic: any new importer is caught |
| `independence` | sibling sub-apps that must not import each other | only the listed modules |
| `forbidden` | everything else, especially "core never reaches the CLI layer, even indirectly" | only the listed `source_modules`, unless written with wildcards (`<pkg>.*.cli`) |

**Why:** a contract with an enumerated list covers exactly what is listed. A
module added later is unchecked, and the run still passes.

**Not checked:** judgement.

- Where a list is unavoidable, say so in a comment above it ("a new subpackage
  outside `cli/` belongs on this list"): it is the only reminder the next person
  gets.
- A package listed as a `forbidden` source also covers its own `cli/`. List its
  non-CLI subpackages instead, and cover its `__init__` with a second contract
  that sets `as_packages = false`.
- `acyclic_siblings` is not a default: it suits a project split by layer, not
  one where each package keeps its own `cli/`.
  [Rationale](#prefer-contracts-whose-coverage-follows-the-code-1)

### Give every `ignore_imports` entry its reason

Put a comment on each `ignore_imports` entry saying why the edge is acceptable,
on its line or above it; one comment may head a group of entries that share
its reason. Leave `unmatched_ignore_imports_alerting` at its default, `error`.

**Why:** an entry that no longer matches then fails the check instead of
lingering as an exemption for code that has moved.

**Checked by:** `lint-setup`.

### Import only what the published package declares

The package a project publishes imports only the standard library, itself, and
what its `[project]` `dependencies` and extras name. Declare a package the code
imports directly, even when another dependency already installs it.

**Why:** the project's own environment also has the development dependencies,
the project's
[development commands](iglootools-cli.md#put-a-projects-own-development-commands-in-iglootools-project)
and every dependency's dependencies. An import of one of those passes every
test, and fails for users.

**Checked by:** `lint-python`.

- **It reads the environment** to know which package provides a module
  (`yaml` is PyYAML's), so install every extra, as `uv sync --all-extras` does.
- **An import for the type checker alone** goes under `if TYPE_CHECKING:`,
  which the check leaves out.
- **It does not see a missing extra:** a module that only an extra installs
  counts as declared. Keep those behind an import contract, as nbkp does for
  PyGithub.

### Find unused code with deadcode

Add `deadcode>=2.7.0,<3.0` to the dev dependency group, run it as
`lint-dead-code` (`uv run --no-sync deadcode <pkg> tests tools`), and list in
`[tool.deadcode]` what runs without being named in the project: commands and
fixtures registered by decorator, Pydantic validators and serializers, the
entry point, and names pytest reads. nbkp's
[pyproject.toml](https://github.com/iglootools/nbkp/blob/main/pyproject.toml)
is a working example.

**Why:** ruff reports an unused import or variable within one file,
but not a function, method or class nothing calls any more. deadcode also
reports commented-out code, which
[general.md](../coding/general.md#code-comments) says to delete.

**Checked by:** `lint-dead-code`.

- Scan the package, its tests and its `tools/` together, so a test helper or a
  `testkit` module counts as used. Code only the tests use is then not reported.
- An exception sits on the line it excuses, with its reason:
  `# noqa: DC04 -- Paramiko calls it on an unknown host key`. The config holds
  only patterns that recur, each with its comment. Declare deadcode's codes to
  ruff with `external = ["DC"]` under `[tool.ruff.lint]`, or `RUF100` reports
  them as unused.
- Delete what deadcode reports, unless it is one of those exceptions. A
  commented-out line that is really prose (`# SSH: StrictHostKeyChecking`) is
  rephrased, not kept as code.
- Review `deadcode --fix` like any other diff, and commit it alone with the
  command in the message
  ([git.md](../coding/git.md#keep-refactoring-apart-from-behaviour-changes)). It
  removes a whole cascade in one pass, but can cut a multi-line function short
  and leave a file that does not parse: run the checks after it, and fix by hand
  what it mangles.
- Retire deadcode once ruff or ty detects unused definitions across files.

### Check what ruff cannot with `repo checks lint python`

The `lint-python` check runs
[`iglootools repo checks lint python`](../iglootools-usage.md) in every Python
project, as part of `lint`.

**Why:** ruff has no rule for these guidelines, and each break is easy to miss
in review: one `@dataclass` among frozen ones, an exit code of 3, a
`urlopen` without a timeout that hangs only when the network does.

**Checked by:** `lint-python`.

- It reads every tracked `.py` file, each finding naming its rule:

  <!-- BEGIN RULES: generated by `iglootools common guidelines rule-tables`, do not edit by hand -->

  | Rule | Checks |
  |---|---|
  | `frozen-dataclass` | [Freeze every data class](../coding/python.md#freeze-every-data-class-but-write-exceptions-as-plain-classes), an exception's excepted |
  | `exit-code` | [Exit with 0, 1 or 2](../coding/cli.md#exit-with-0-1-or-2), for a literal code given to `typer.Exit`, `sys.exit` or `SystemExit` |
  | `network-timeout` | [Bound every network operation with a timeout](../cross-cutting-concerns/resilience.md#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it), for `urlopen`, `socket.create_connection` and `http.client`'s connections; ruff's `S113` covers `requests` |
  | `output-option` | [Select the output format with `-o/--output`](../coding/cli.md#select-the-output-format-with--o--output-and-write-a-file-with--f--file), for an `Option` declaring `--output` or `--file` |
  | `undeclared-import` | [Import only what the published package declares](#import-only-what-the-published-package-declares), for the package's own files, except under `if TYPE_CHECKING` |

  <!-- END RULES -->

- Silence a finding with a comment naming the rule and the reason, on its line
  or alone on the line above: a data class that a lock guards while it changes
  in place is one.

## Tests

### Run test suites in parallel with pytest-xdist

Add `pytest-xdist` to the dev dependency group. Each test suite runs with
`-n auto` unless its `workers` setting says otherwise
([mise.md › Run the checks through iglootools](mise.md#run-the-checks-through-iglootools)),
which suits every suite whose tests are isolated: each working under its own
`tmp_path`, taking its dependencies as fakes, and sharing no module-level state.

```toml
[tool.iglootools.test.suites.unit]
paths = ["tests/"]
ignore = ["tests/integration_fs/"]
quick = true
```

**Why:** one worker per CPU keeps the suite running in seconds as it grows
([Shorten every feedback loop](../philosophy.md#shorten-every-feedback-loop)).

**Checked by:** `lint-setup`.

- Keep `-n` out of `addopts`, which applies to every invocation: one test run by
  hand, or under `--pdb`, would also start a worker per CPU, and under xdist a
  debugger has no interactive terminal.
- A test that passes alone and fails under `-n auto` depends on state another
  test leaves behind, or on order. Fix the isolation rather than dropping
  `-n auto`.
- A suite that shares a resource too expensive to duplicate per worker, such as
  a Docker environment started once per session, sets `workers` to a small
  number or `"0"`, with a comment naming the resource.

### Fail the tests on a resource left open

Make the warnings about a file, a socket or a child process that is never closed
fail the test, in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
filterwarnings = [
  "error::ResourceWarning",
  "error::pytest.PytestUnraisableExceptionWarning",
]
```

**Why:** Python hides a `ResourceWarning` by default, so a leak that breaks
[python.md › Open every resource in a `with` block](../coding/python.md#open-every-resource-in-a-with-block)
goes unnoticed.

**Checked by:** `lint-setup`.

- **Both entries are needed.** Python gives the warning while discarding the
  object, where no exception can propagate, so pytest reports the error as the
  second warning. That one also shows any other exception raised in a `__del__`.
- **The failure can land on a later test** than the one that leaked, since it
  comes when Python discards the object. The message names the object, such as
  `unclosed <socket.socket ...>`.
- **A resource that something still refers to at the end** may go unreported. To
  hold a release that matters, test it from the other side: a peer that sees the
  connection close.
- **A leak in a library** gets an `ignore` entry for its own message after these
  two, with a comment that names the library.

### Enforce the patching rule

Enforce
[testing.md › Patch only in the three documented cases](../coding/testing.md#patch-only-in-the-three-documented-cases-and-list-each-one)
and [testing.md › Python](../coding/testing.md#python) with pytest and ruff, in
three steps.

**Why:** a rule only reviewers enforce is broken in the first rushed change,
and nothing reports it.

**Checked by:** `lint-setup`.

1. **Replace the `monkeypatch` fixture** in the root `tests/conftest.py` with
   one that calls `pytest.fail` and says why
   ([tests/conftest.py](../../tests/conftest.py) is a working example). A
   fixture defined there overrides pytest's for every test below it. Not
   `-p no:monkeypatch` in `addopts`: pytest loads its built-in plugins before it
   reads `addopts` from `pyproject.toml`, so the flag works only on the command
   line.

2. **Ban what is left with ruff.** `TID251` (`banned-api`) bans `unittest.mock`
   and `pytest.MonkeyPatch`, the only ways to patch once the fixture is gone,
   each with a message pointing at the rule
   ([pyproject.toml](../../pyproject.toml) is a working example).

3. **Mark each exception at its import**, with its category, not in
   `per-file-ignores`: ruff does not report a stale `per-file-ignores` entry,
   while `RUF100` reports a stale `noqa`. A file that patches in several tests
   defines its own `monkeypatch` fixture in the test module, never in a
   `conftest.py`, where it would re-enable patching for the whole directory
   (`patching-fixture` reports one).

   ```python
   from pytest import MonkeyPatch  # noqa: TID251 -- (c) HOME, read by a library below any seam


   @pytest.fixture
   def monkeypatch() -> Iterator[MonkeyPatch]:
       """Patching is allowed in this file only: see docs/guidelines/testing.md › Patches."""
       with MonkeyPatch.context() as patch:
           yield patch
   ```

- Give `tests/conftest.py` a `chdir` fixture over `contextlib.chdir`, undone at
  the end of the test:

  ```python
  @pytest.fixture
  def chdir() -> Iterator[Callable[[Path], None]]:
      """Change the working directory until the end of the test."""
      with contextlib.ExitStack() as stack:
          yield lambda path: stack.enter_context(contextlib.chdir(path))
  ```

- The patch table in `docs/guidelines/testing.md` › Patches stays the one list
  of reasons. Each `noqa` comment carries a short form of its row.

- A patch already in place on adoption, listed as **pending** as
  [testing.md](../coding/testing.md#patch-only-in-the-three-documented-cases-and-list-each-one)
  says, gets its `noqa` like any other, so the checks go in before the tests
  are converted.

### Run the tests apart from the repository that starts them

A suite whose tests or code under test run git clears git's repository
variables before the first test, in a `pytest_configure` hook in the root
`tests/conftest.py` ([tests/conftest.py](../../tests/conftest.py) is a working
example):

```python
def pytest_configure() -> None:
    """Clear the variables that point git at a repository, before any test runs."""
    names = subprocess.run(
        ["git", "rev-parse", "--local-env-vars"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    for name in names & os.environ.keys():
        del os.environ[name]
```

**Why:** `git rebase --exec` in a linked worktree, and every git hook, runs its
command with `GIT_DIR` set to the repository being worked on. Inherited, it
overrides `git -C` and `cwd=`, so a fixture's `git init`, `commit` or `tag`
lands in that repository instead of `tmp_path`. In iglootools/common, a
fixture's `git init --bare` once marked the real checkout bare, which every
worktree's config shares.

**Checked by:** `lint-setup`.

- `git rev-parse --local-env-vars` lists every variable that names a
  repository, its index or its configuration (`GIT_DIR`, `GIT_WORK_TREE`,
  `GIT_INDEX_FILE`, `GIT_CONFIG_PARAMETERS`, …), as the installed git knows
  them, so the list never goes stale.
- It is not patching: it needs no `noqa` and no row in the patch table.
- Give it a test that runs a test using the git fixtures in a child pytest with
  `GIT_DIR` set to a throwaway repository, and checks that repository is
  unchanged, as
  [tests/test_conftest.py](../../tests/test_conftest.py) does. Nothing else
  notices the hook being dropped until the next incident.

## Rationale

### Target the latest stable Python, unless others install the package

Supporting an older Python costs more than it is worth here. Every feature newer
than the floor is off-limits, a separate check (`vermin`) is needed to enforce
that fully because ruff's and ty's targets miss cases, and CI has to test a
version nobody develops on. An application's users can get a current interpreter
in one step:

- `uv tool install <tool>` downloads a managed Python when the system has no
  matching one, so the distribution's `python3` does not matter.
- `pipx install --python <path-to-python3.X> <tool>` works the same way with an
  interpreter installed by any other means (mise, pyenv, a PPA, Homebrew).

The system `python3` of an LTS distribution is therefore not a constraint, and
the projects do not track it.

A library is imported by its consumers' interpreter, whichever version that is,
so its floor follows the oldest consumer. For a library used only by iglootools
projects that range is small, and the floor rises as the projects move.

### Pin the build backend explicitly

The custom manager in [renovate/python.json](../../renovate/python.json) uses
two patterns under the `recursive` strategy: the first isolates the array, the
second captures every pin within it. The obvious single pattern, anchored on the
field name, extracts only the first pin, since the anchor is consumed by the
first match. That fails quietly: Renovate keeps updating one dependency, and the
build closure looks maintained. In photree it extracted one of ten pins.

### Guard against a `0.0.0` release

Building the wheel from an sdist is safe: hatchling writes the resolved version
into the sdist's `PKG-INFO` and reads it back, verified by building from an
extracted sdist with no `.git`. `uv build --sdist --wheel` (both from source),
which `iglootools repo python build` runs, is mildly preferable at no cost, but
it is not a workaround for a broken path. Building from a source tree with
`.git` removed is what yields `<pkg>-0.0.0-py3-none-any.whl` and exits 0.

### Let `[deps.uv]` install the environment, and mise only source it

mise's cookbook says that with `[deps.uv]` enabled, creating the venv is the
deps provider's job. Measured on a fresh clone with `"create|source"`,
`mise install` announced `creating venv with uv at: …` and then failed on its
own result: `error: Failed to create virtual environment / Caused by: A virtual
environment already exists at: .venv`, then `WARN uv venv creation failed`. With
`"source"` the same clone installs silently, and the first `mise run` lets
`[deps.uv]` create and populate `.venv`.

### Invoke tools through `uv run --no-sync <tool>` in mise tasks, not bare

Measured in a multi-project checkout, the current project's venv landed at
`PATH` position 16 and a foreign one at position 1. `uv run --no-sync` was not
measurably slower than a bare invocation. It also covers the first `mise run` on
a fresh clone, when `.venv` does not yet exist and nothing of the project's is
on `PATH`.

### Prefer contracts whose coverage follows the code

Run against nbkp and photree with the root package as ancestor,
`acyclic_siblings` reported cycles between each module's `cli/` subpackage and
the shared CLI wiring below them, which is layering both projects intend.
