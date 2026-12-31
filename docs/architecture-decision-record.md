# Architecture Decision Record

The decisions taken on this repository that someone would otherwise argue about
again, newest at the bottom. An entry is never edited to change its decision: a
new entry supersedes it, so the log keeps what was believed at the time. The
format is in
[architecture-decision-record.md › Record architectural decisions](../guidelines/documentation/documents/architecture-decision-record.md#record-architectural-decisions-in-an-append-only-log).

<!-- toc -->
**On this page**

- [ADR-001 — Check the pins on common offline, trusting uv.lock and IGLOOTOOLS_VERSION's name](#adr-001--check-the-pins-on-common-offline-trusting-uvlock-and-iglootools_versions-name)
  - [Context](#context)
  - [Decision](#decision)
  - [Rationale](#rationale)
  - [Consequences](#consequences)
- [ADR-002 — Keep pyright as the type checker, rather than switching to ty](#adr-002--keep-pyright-as-the-type-checker-rather-than-switching-to-ty)
  - [Context](#context-1)
  - [Decision](#decision-1)
  - [Rationale](#rationale-1)
  - [Consequences](#consequences-1)
- [ADR-003 — Enable every ruff rule, except those our conventions are against](#adr-003--enable-every-ruff-rule-except-those-our-conventions-are-against)
  - [Context](#context-2)
  - [Decision](#decision-2)
  - [Rationale](#rationale-2)
  - [Consequences](#consequences-2)
- [ADR-004 — Install the iglootools command through uv in every project, Python or not](#adr-004--install-the-iglootools-command-through-uv-in-every-project-python-or-not)
  - [Context](#context-3)
  - [Decision](#decision-3)
  - [Rationale](#rationale-3)
  - [Consequences](#consequences-3)
- [ADR-005 — Load only the guideline indexes into every session](#adr-005--load-only-the-guideline-indexes-into-every-session)
  - [Context](#context-4)
  - [Decision](#decision-4)
  - [Rationale](#rationale-4)
  - [Consequences](#consequences-4)
- [ADR-006 — Adopt a release in a temporary worktree, not in the project's checkout](#adr-006--adopt-a-release-in-a-temporary-worktree-not-in-the-projects-checkout)
  - [Context](#context-5)
  - [Decision](#decision-5)
  - [Rationale](#rationale-5)
  - [Consequences](#consequences-5)
- [ADR-007 — Remove `--in-place` from adopt: the worktree is the only way to adopt](#adr-007--remove---in-place-from-adopt-the-worktree-is-the-only-way-to-adopt)
  - [Context](#context-6)
  - [Decision](#decision-6)
  - [Rationale](#rationale-6)
  - [Consequences](#consequences-6)
- [ADR-008 — Load the plugin from the working tree in common's own sessions](#adr-008--load-the-plugin-from-the-working-tree-in-commons-own-sessions)
  - [Context](#context-7)
  - [Decision](#decision-7)
  - [Rationale](#rationale-7)
  - [Consequences](#consequences-7)
- [ADR-009 — Type-check with ty, every rule an error, instead of pyright](#adr-009--type-check-with-ty-every-rule-an-error-instead-of-pyright)
  - [Context](#context-8)
  - [Decision](#decision-8)
  - [Rationale](#rationale-8)
  - [Consequences](#consequences-8)
- [ADR-010 — Generate the shared workflows' callers from templates in common](#adr-010--generate-the-shared-workflows-callers-from-templates-in-common)
  - [Context](#context-9)
  - [Decision](#decision-9)
  - [Rationale](#rationale-9)
  - [Consequences](#consequences-9)
- [ADR-011 — Wire the plugin's hooks in common's project settings, not through CLAUDE_CODE_PLUGIN_DIRS](#adr-011--wire-the-plugins-hooks-in-commons-project-settings-not-through-claude_code_plugin_dirs)
  - [Context](#context-10)
  - [Decision](#decision-10)
  - [Rationale](#rationale-10)
  - [Consequences](#consequences-10)
- [ADR-012 — Copy the plugin's skills and agents into common's .claude/](#adr-012--copy-the-plugins-skills-and-agents-into-commons-claude)
  - [Context](#context-11)
  - [Decision](#decision-11)
  - [Rationale](#rationale-11)
  - [Consequences](#consequences-11)
- [ADR-013 — Fix in every adoption what has one right result](#adr-013--fix-in-every-adoption-what-has-one-right-result)
  - [Context](#context-12)
  - [Decision](#decision-12)
  - [Rationale](#rationale-12)
  - [Consequences](#consequences-12)
- [ADR-014 — Run commands, not mise tasks, in every project](#adr-014--run-commands-not-mise-tasks-in-every-project)
  - [Context](#context-13)
  - [Decision](#decision-13)
  - [Rationale](#rationale-13)
  - [Consequences](#consequences-13)
- [ADR-015 — Give no mise task to what is one iglootools command](#adr-015--give-no-mise-task-to-what-is-one-iglootools-command)
  - [Context](#context-14)
  - [Decision](#decision-14)
  - [Rationale](#rationale-14)
  - [Consequences](#consequences-14)
<!-- tocstop -->

## ADR-001 — Check the pins on common offline, trusting uv.lock and IGLOOTOOLS_VERSION's name

**Date:** 2026-11-21 **Status:** Accepted — superseded in part by ADR-004, which
gives every project a `uv.lock`

### Context

Every iglootools project pins a release of this repository in several places:

| Pin | Example | Where |
|---|---|---|
| a reusable workflow, by commit SHA with the tag in a comment | `uses: iglootools/common/.github/workflows/reusable-release.yml@8bd88a2… # v1.33.1` | `.github/workflows/` |
| the `iglootools` command, by tag | `iglootools @ git+https://github.com/iglootools/common@v1.33.1` | `pyproject.toml` (Python projects) |
| a Renovate preset, by tag | `github>iglootools/common//renovate/base#v1.33.1` | `renovate.json` |
| the release the uvx alias runs | `IGLOOTOOLS_VERSION = "v1.33.1"` | `mise.toml` (projects without Python) |

`iglootools common adopt` moves them all to a release. Two things can drift
without anything failing. A pin can be added in a file adopt never reads, or
spelled in a way its rewrite does not recognise, so the next adopt leaves it
behind. And a pin can be edited by hand to disagree with the others, most
dangerously a workflow SHA that is not the commit its `# vX.Y.Z` comment names.

The check has to run as a lint, in every project's CI, where there may be no
GitHub token and no network access worth depending on.

### Decision

- **adopt finds pins in every tracked file that mentions common**, lock files
  aside, instead of a list of file names. A file nobody thought to list cannot
  hide a pin.
- **`iglootools common check-pins` runs offline, as each project's
  `lint-common-pins` task.** It finds every pin with patterns deliberately
  broader than adopt's rewrite, and fails when:
  - adopt would not move one, which is the drift between the files and the
    rewrite;
  - two pins name different releases;
  - a SHA pin has no `# vX.Y.Z` comment naming its release;
  - in a project with a `uv.lock`, the pins disagree with the release it locked,
    or a workflow SHA is not the commit it recorded for that release.
- **It trusts two things it does not verify:**
  - **uv.lock's record of which commit the tag named.** `uv lock` asked GitHub
    once, when adopt ran it, and wrote
    `common?rev=v1.33.1#<commit>`. `lint-lock-uv` keeps `rev` in step with
    `pyproject.toml`, and the release-tag ruleset keeps the tag from moving, so
    the recorded commit stays true.
  - **`IGLOOTOOLS_VERSION`'s name.** The variable is a pin on common because the
    `IGLOOTOOLS` alias beside it builds the common URL from it, and the
    `# renovate:` comment above it names `depName=iglootools/common`. The check
    does not read either line.

### Rationale

Running offline keeps the lint usable where it matters: in CI on every pull
request, including Renovate's and those from forks, and on a laptop without a
token. The checks it makes catch the failures seen in practice: a pin left
behind by a fixed file list, and SHAs and tags drifting apart.

Alternatives not pursued:

- **Verify every pin against GitHub inside the lint.** It would check each
  workflow SHA against its tag's real commit in every project. It needs a token
  and network access in CI, so a GitHub outage or a rate limit fails unrelated
  pull requests, and pull requests from forks get no token at all. The local
  `--online` variant below keeps the benefit without putting it on CI's path.
- **Add a `--online` option, for local runs and for adopt.** Worth having, and
  the natural next step if a limitation below ever bites. Not built yet, because
  adopt always writes the SHA GitHub returns, so only a hand edit can get one
  wrong.
- **Record the tag's commit for projects without Python**, for example as a
  comment next to `IGLOOTOOLS_VERSION` or in a lock file of our own. It would
  let the offline check verify their workflow SHAs. But it is one more pin to
  keep in step, written by hand or by adopt, guarding against a hand edit that
  the same hand could make to the record.
- **Give projects without Python a minimal `pyproject.toml`**, so uv locks the
  command and the check gets `uv.lock`'s record everywhere. It brings Python
  scaffolding, a `.venv` and a uv lock check into repositories that have no
  Python, to serve one lint.
- **Pin the uvx alias by commit SHA instead of tag.** It would make the release
  unambiguous without a record. But Renovate's tag tracking and the readable
  `v1.33.1` would go, and the workflow pins would still need their comment.
- **Read the `IGLOOTOOLS` alias, or the Renovate comment, to confirm the
  variable is a pin on common.** Cheap, and it would close the second
  limitation. Left out because both projects that use the variable define the
  alias the same way, from the guideline's example, and a mismatch would break
  every task that calls `$IGLOOTOOLS` at once, which is louder than any lint.
- **Keep a list of files for adopt, and have the lint check the list.** It
  moves the drift to the list instead of removing it.

### Consequences

- **In projects without a `uv.lock`** (alberta-hiking-resources, network-infra),
  a workflow SHA edited by hand to the wrong commit, with its `# vX.Y.Z` comment
  left right, passes the check. adopt and Renovate always write the right one.
- **`IGLOOTOOLS_VERSION` counts as a pin on common by its name.** A variable of
  that name used for something else would be checked and moved as one.
- **A moved tag would make uv.lock's record wrong.** The release-tag ruleset
  forbids moving one; if it were ever lifted, this decision would need
  revisiting.

**Retire this** when a project's CI can rely on a token and network access for
its lints, or when a wrong SHA or a misnamed variable gets through: then add
the `--online` verification and run it from adopt, or from CI.

## ADR-002 — Keep pyright as the type checker, rather than switching to ty

**Date:** 2026-11-22
**Status:** Superseded by ADR-009, which switches to ty

### Context

Every Python project type-checks with pyright, in strict mode, tests included,
as
[python-tooling.md](../guidelines/project-setup/python-tooling.md#type-check-with-ty-every-rule-an-error-tests-included)
asks; common, nbkp and photree reached zero errors on 2026-11-22. Astral's ty
is a faster alternative, still pre-1.0 (0.0.107 at the time), releasing several
times a week. We re-evaluated pyright against ty twice: on the code as it was
before strict mode, and again once it passed strict mode.

Before strict mode, ty reported 12, 28 and 42 findings in common, nbkp and
photree, mostly false positives. Once the projects passed strict mode it
reported 20, none a real bug:

- 9 already suppressed for pyright: ty reads neither `# pyright: ignore[...]`
  nor the mypy-style `# type: ignore[arg-type]`.
- 6 deliberate invalid writes in nbkp's tests, inside
  `pytest.raises(ValidationError)`. ty sees pydantic's frozen fields as
  read-only, which pyright does not; the tests are correct.
- 5 false positives from ty's inference: narrowing across the `case` branches
  of a tuple `match`, a `match` covering every member of an enum, narrowing
  inside a nested function, and generic types between two functions.

ty did not report what strict mode found before the projects were fixed: in
common, the three `match` statements that handled only some cases, the untyped
empty lists, and the private functions used from tests. Its 165 rules have no
equivalent for most of strict mode:

| Strict-mode check | ty |
|---|---|
| a `match` that misses a case | none; only a function that then returns nothing, not code that carries on after the `match` |
| values of unknown type | only calls to functions with unknown signatures |
| missing parameter or return annotations | none |
| a `_private` name used from another module | none |
| a bare `list` or `dict` | `missing-type-argument` |
| a check or cast that cannot fail | `redundant-condition`, `redundant-cast` |
| a suppression no longer needed | `unused-ignore-comment` |

### Decision

- **Keep pyright, in strict mode, as the type checker and `lint-types` gate for
  the foreseeable future.**
- **Do not run ty alongside it in CI.** Anyone may try ty as an editor language
  server; nothing depends on it.

### Rationale

Switching would let the strict baseline erode without anything failing: new
code could bring in values of unknown type, unannotated functions and partial
`match` statements, which ty does not check. ty's advantage is speed, and
pyright already checks each project in about two seconds. On top of that, ty
has no compatibility promise before 1.0 and releases several times a week, its
five false positives on our code would each need a `# ty: ignore`, and every
existing `# pyright: ignore` would need rewriting in its syntax.

Alternatives not pursued:

- **Switch to ty.** Faster, and more precise on pydantic's frozen fields, but
  it gives up most of what strict mode checks.
- **Run both in CI.** It adds nothing pyright misses on our code, and doubles
  the suppressions: every correct line ty misreads needs its own ignore.
- **Run ty in CI as an advisory, non-blocking check.** A check nobody has to
  act on is noise that teaches everyone to ignore it.

### Consequences

- The projects keep pyright's slower check, about two seconds each, which does
  not matter at their size.
- ty's real strengths, such as reading pydantic's frozen fields as read-only,
  go unused.
- Suppressions stay in pyright's syntax only.

**Retire this** when ty reaches a stable 1.0 with equivalents for at least
`match` exhaustiveness and unknown-type reporting: then re-run the comparison
(`uvx ty@<version> check` on each project) and decide again.

## ADR-003 — Enable every ruff rule, except those our conventions are against

**Date:** 2026-11-22
**Status:** Accepted

### Context

Ruff's default rule set (about 400 rules in 0.17) leaves out most of what it
can check. A first pass selected only the rules that enforce a written
guideline, such as `PERF401` for
[building a collection in one expression](../guidelines/coding/python.md#build-a-collection-in-one-expression-not-by-appending).
That still left off rules that make the code stricter without contradicting
anything we do: unused arguments, boolean positional parameters, magic numbers,
`pathlib` over `os.path`, exception messages built at the `raise`.

### Decision

Every project selects `ALL`, and ignores only a rule that a convention is
against, or that fights a tool we use. Each ignored rule is listed here with
its reason:

| Ignored | Why |
|---|---|
| `D203`, `D212` | Each is the opposite of a rule we keep. `D211`: no blank line before a class docstring, which is also what the formatter writes. `D213`: a multi-line docstring opens with `"""` alone and starts its summary on the next line, so the summary lines up with the detail below it. |
| `CPY001` | The repository's LICENSE covers every file; a header per file repeats it. |
| `TC001`–`TC003` | They move imports into a `TYPE_CHECKING` block, which [python.md](../guidelines/coding/python.md#import-at-module-level-and-defer-with-lazy-import) rules out. |
| `RET505`–`RET508` | They delete the explicit `else` [python.md](../guidelines/coding/python.md#prefer-match-and-explicit-branches-over-chains-and-early-returns) asks for. |
| `C901`, `PLR0911`, `PLR0912` | They count each `case` of a `match`, so they penalise the flat dispatch python.md prefers. `PLR0915` (`max-statements = 30`) still keeps functions short. |
| `PLR0913` | Keyword seams ([python.md](../guidelines/coding/testing.md#make-a-seam-a-keyword-parameter-whose-default-is-the-real-function)) add parameters by design. `PLR0917` still caps the positional ones at five. |
| `S603`, `S607` | `S603` flags every `subprocess` call made with an argument list, the form [general.md](../guidelines/coding/general.md#escape-interpolated-text-or-keep-it-apart-from-markup) asks for; `S607` flags a program found on `PATH`, which is how mise provides tools. |
| In `tests/**`: `D1`, `S101`, `PLR2004`, `S105`–`S107` | A test's name says what it checks, so [it needs no docstring](../guidelines/coding/general.md#document-every-public-module-class-and-function); pytest asserts with `assert`; a test's literals are its specification; the "secrets" are fakes or keyring entry names such as `passphrase_id`. `S108` stays on in tests: a test writes under `tmp_path`, and a `/tmp` path used only as data carries a `noqa`. |

The rules ruff's documentation lists as conflicting with the formatter stay
on as well. `E501` catches the strings, comments and docstrings the formatter
leaves long, and since ruff 0.9 the formatter joins implicitly concatenated
strings itself, so `ISC001` no longer fights it. `COM812` still can: the
formatter may leave a call's last arguments on one line without a trailing
comma, which the rule then adds, and the formatter then splits one argument per
line. Running `ruff check --fix` and `ruff format` twice settles it, and
`ruff format` prints a warning about the rule on every run.

Two settings go with it: `ban-relative-imports = "all"`, since every project
imports absolutely, and `PLW1514` selected by name with `preview = true` and
`explicit-preview-rules = true`, because it is still a preview rule and `ALL`
selects stable rules only.

A project's own exception goes in its `pyproject.toml` with its reason, as
narrow as it reaches, such as photree's `DTZ001` for EXIF times that carry no
offset.

### Rationale

- A rule that is on catches the mistake when it is made; a rule nobody enabled
  catches nothing. Listing what is off, with a reason, is shorter than listing
  what is on, and makes each exception an explicit choice.
- Rules that only enforce a taste we do not hold are rare once the conflicts
  above are out: the rest describe code we would accept anyway.
- `D401` (an imperative docstring summary) and `TID252` (absolute imports) set
  conventions the guidelines had not written down; both were adopted rather
  than ignored.

### Consequences

- A ruff upgrade turns on the rules it adds, so a Renovate pull request for ruff
  can fail `lint-ruff`. Fix the new findings in that pull request, or add the
  rule here with its reason.
- Rules for frameworks we do not use (Airflow, Django, FastAPI, NumPy, pandas)
  are selected too. They never fire, and need no entry.
- The first adoption rewrote much of nbkp and photree: absolute imports,
  keyword-only booleans, error types that build their own message.

**Retire this** if ruff's default set grows to cover what `ALL` adds, or if the
ignore list grows long enough that selecting rule families would be shorter.

## ADR-004 — Install the iglootools command through uv in every project, Python or not

**Date:** 2026-11-22 **Status:** Accepted — supersedes ADR-001's rejection of a
minimal `pyproject.toml` for projects without Python

### Context

Python projects install the `iglootools` command as a uv dev dependency;
projects without Python (alberta-hiking-resources, network-infra) ran it
through uvx, with the release named in `IGLOOTOOLS_VERSION` in `mise.toml`.
ADR-001 weighed giving those projects a minimal `pyproject.toml` instead, and
rejected it as Python scaffolding brought in to serve one lint.

Two things have changed since. The reusable workflows need to call the command
for the logic they still copy between projects (the release-tag guard, the link
report, the Test PyPI version), and they run in every project, so they need one
way to call it. And uvx pins the command's release but not its dependencies:
each runner resolves Typer, Rich and the rest again, so a project's checks can
break with no change in the project.

### Decision

- **Every project installs the command as a uv dev dependency**, pinned to the
  release tag, with `uv.lock` committed, and runs it as
  `uv run --no-sync iglootools`.
- **A project without Python has a `pyproject.toml` for the command alone**:
  a virtual project (`package = false`) whose `[project]` table names only
  `name`, `version` and `requires-python`, with a comment saying why the file
  is there. Its `mise.toml` sets up uv as a Python project's does.
- **The uvx form goes**: `IGLOOTOOLS_VERSION`, its Renovate manager, and its
  handling in `check-pins` and `adopt`.

### Rationale

- One way to call the command lets a shared workflow use it in any project,
  so logic now copied into several workflows moves into one tested command.
- `uv.lock` pins the whole dependency tree, with hashes, everywhere.
- `check-pins` gets `uv.lock`'s record in every project, which retires both of
  ADR-001's limitations: it now verifies the workflow SHAs everywhere, and no
  variable counts as a pin by its name.
- `adopt`, `check-pins`, the Renovate presets and the guidelines lose their
  second branch.

Alternatives not pursued:

- **Keep uvx, and give each project a `mise` task that wraps either form.**
  One name for the workflows to call, but the dependencies stay unlocked and
  every tool keeps both branches.
- **Install the command with mise's `pipx:` backend.** mise would pin it in
  `mise.lock`, but only the command, not its dependencies, and a git tag is an
  awkward version for that backend.

### Consequences

- alberta-hiking-resources and network-infra carry a `pyproject.toml`,
  `uv.lock` and `.venv` that do not make them Python projects. The comment in
  `pyproject.toml` says so.
- Renovate opens lock updates for the command's dependencies in those projects
  too, grouped with their other updates.
- A workflow that calls the command sets up mise and syncs the environment
  first, which adds tens of seconds even to a run that ends up doing nothing.

**Retire this** if the command is published to PyPI with its dependencies
pinned, or if the shared workflows stop needing it.

## ADR-005 — Load only the guideline indexes into every session

**Date:** 2026-11-25 **Status:** Accepted

### Context

The plugin reached an agent through three mechanisms. A `SessionStart` hook
emitted `applying-the-guidelines.md`, `coding/general.md` and `coding/git.md` in
full, and `coding/python.md` in a project that tracks a `.py` file. A
`guidelines` skill, scoped to file paths, carried a routing table to the
`project-setup/` and `documentation/` files, the pass to make before calling a
change done, and advice on finding code. And the directory `README.md` files
routed people to the same guidelines as the skill did agents, with triggers that
differed from the skill's.

Each guideline was routed from two places that drifted, which file loaded how
had to be learned from three, and every session paid for the coding rules in
full, a commit-message rule included, whether its task touched code or not.

### Decision

- **The hook emits the indexes and nothing else of the shared guidelines**:
  `guidelines/README.md` and every directory's `README.md`, then the project's
  guidelines entry file and the list of its other guidelines files, as before.
- **The indexes are the only route.** Each lists every file under its
  directory, templates included, with the change that should send a reader
  there, as precisely as the skill's table was.
- **The `guidelines` skill goes.** What it held that no guideline did becomes
  a rule: the check before calling a change done in
  `applying-the-guidelines.md`, and finding code with the language server in
  `claude-code.md`.

### Rationale

- One route per guideline, read by people and agents alike, cannot drift from a
  second one.
- A session pays for a few small tables and the guidelines its work reaches.
- A new directory is loaded by the hook without changing it, and a new file
  needs one line, in the index a test already checks.

Alternatives not pursued:

- **Keep loading the coding guidelines in full.** They apply to most changes,
  but not to all, and the index line that sends an agent to them costs a
  sentence rather than a file.
- **Keep the skill, trimmed to a reminder to use the indexes.** Its path
  trigger re-surfaced the routing in the middle of a long session, but it was a
  second place saying the same thing, which is what this decision removes.

### Consequences

- An agent follows a rule only once it has read the file, so a session that
  skips the index's row writes code without `general.md` in front of it. The
  hook's header asks for every matching file to be read in full before the
  change.
- Nothing re-prompts in the middle of a session, as the skill's path trigger
  did; after a compaction the hook emits the indexes again.

**Retire this** if agents are seen to skip the guidelines the indexes route
them to: restore the path-scoped skill as a reminder, or load the coding
guidelines in full again.

## ADR-006 — Adopt a release in a temporary worktree, not in the project's checkout

**Date:** 2026-11-28 **Status:** Accepted — superseded in part by ADR-007, which
removes `--in-place`

### Context

`iglootools common adopt`, and so `adopt-all`, did its work in the project's own
checkout: it required no changes and no untracked files, switched to the
default branch, created the release branch, committed and pushed there, and
switched back once the pull request merged. adopt-all refused to start when any
project's checkout had changes or a default branch ahead of GitHub's.

The checkout is where people and agent sessions work on the project. An adopt
is mechanical, and nobody reviews it in the editor, yet it could not run while
anyone had work in progress, and it switched branches under any session that
started while it ran.

### Decision

- **adopt works in a temporary worktree by default**, made under the system's
  temporary directory from `origin/<default branch>`, and removed once the
  branch is pushed, whether the steps in it succeeded or not.
- **The checkout is never switched, and its files change only by a safe
  fast-forward.** Once the pull request merges, the local release branch is
  deleted, unless a checkout has it, and the default branch is fast-forwarded
  only where that is safe: moved by its ref when no checkout has it, merged
  forward when the checkout that has it has no changes, and left alone, saying
  why, otherwise.
- **adopt-all checks only that each `origin` is reachable** before changing
  anything; the checkouts' branches and changes no longer matter.
- Three options remain: `--in-place` on `adopt`, to work in the checkout for
  someone who means to finish the branch by hand; `--keep-worktree`, to keep the
  worktree of a failed step to inspect; `--skip-fast-forward`, to leave the
  default branch where it is.

### Rationale

- A worktree shares the repository's refs, so a branch it pushes, and a branch
  an earlier run left, are the same branches the checkout sees: resuming works
  as before, and a hand fix after `--no-merge` is a `git switch` away.
- Starting from `origin/<default branch>` rather than the local one makes a
  stale or diverged local branch irrelevant to what the pull request contains.
- The worktree only ever holds pins and a `uv.lock` the next run regenerates,
  so removing it on failure loses nothing a rerun cannot redo.

Alternatives not pursued:

- **Keep working in the checkout, and wait until it is clean.** A checkout with
  a long-running session in it is rarely clean, and waiting does not stop the
  adopt switching branches under a session that starts meanwhile.
- **A worktree under the workspace or inside each project.** Easier to find,
  but a crashed run leaves a directory beside the projects or one each of them
  has to ignore; under the temporary directory, `git worktree prune` forgets it.

### Consequences

- mise refuses a `mise.toml` it has not been told to trust, and a fresh
  temporary path never has been, so `uv lock` runs with
  `MISE_TRUSTED_CONFIG_PATHS` set to the worktree for that one command.
- `mise exec` in the worktree installs its `[deps.uv]` environment there, about
  a second and a half from uv's cache, gone with the worktree.
- `--keep-worktree` keeps only a worktree whose own steps failed: a pull request
  that fails its checks does so after the worktree is gone, with everything it
  held already pushed.

## ADR-007 — Remove `--in-place` from adopt: the worktree is the only way to adopt

**Date:** 2026-11-28 **Status:** Accepted — supersedes ADR-006's `--in-place`

### Context

ADR-006 kept `--in-place` on `repo adopt-common`, to work in the checkout
itself for someone who means to finish the branch by hand. The flag switches
the checkout to the default branch and branches from there, so it fails
whenever another worktree holds the default branch, and it switches the
branch under any session working in that checkout. Its name hides both: an
agent asked to keep the main checkout untouched read "in place" as "in the
worktree I am in", ran it there, and it failed on `git switch main`.

### Decision

- **`--in-place` is removed.** adopt always works in a temporary worktree.
- To finish the branch by hand, run adopt with `--no-merge` (and
  `--skip-fast-forward`), then check the pushed branch out in any worktree,
  add commits, push, and merge it once green. Every project's adoption of
  4.0.0 was done this way.

### Rationale

- The default mode already covers the flag's purpose: the branch it pushes is
  in the repository's refs, a `git switch` away from any worktree, as ADR-006's
  rationale says.
- One mode is one code path: the clash check between `--in-place` and the
  worktree options, and the in-place branches of the plan, the run and the
  tidy-up, go with it.
- Renaming it, to `--switch-checkout` or `--main-checkout`, was considered. The
  first still offers a mode nobody needs; the second is wrong, since the flag
  works in whichever checkout runs it, not the main one.

### Consequences

- Removing an option is an interface change, but nothing scripts the flag (no
  skill, task or workflow passes it) and people typed it by hand, so it ships
  without a major release.
- adopt no longer refuses a checkout with changes or untracked files: it never
  works there.

## ADR-008 — Load the plugin from the working tree in common's own sessions

**Date:** 2026-12-16 **Status:** Superseded by ADR-011, which wires the hooks in
the project again

### Context

Common did not load its own plugin. An installed plugin is a released copy, and
in common that copy is behind the branch: the hook would inject the released
guidelines while the branch changes them, links in the injected text led into
the cache, and audits checked a branch against the guidelines it replaces. So
`AGENTS.md` had the agent read the indexes by hand, one plugin hook was wired
again in `.claude/settings.json` from a generator that named every hook script
and whether common wired it, and the skills and agents ran only under
`claude --plugin-dir .`, which nobody remembered to type. Common used less of
the plugin than it shipped, and a new hook did not reach common at all unless
someone decided to wire it.

Each of those reasons was against a released copy, not against the plugin. A
copy of the working tree answers all of them.

### Decision

- **Common's `mise.toml` sets `CLAUDE_CODE_PLUGIN_DIRS = "{{config_root}}"`**,
  and Claude Code, from 2.1.280, loads the plugin from that directory as
  `--plugin-dir` would: every hook, skill and agent, under its own names
  (`/iglootools:audit-pr`, `iglootools:auditor`), with `${CLAUDE_PLUGIN_ROOT}`
  the checkout.
- **Common's `.claude/` keeps only what the plugin must not ship.** The
  generated hook wiring, `iglootools common project-hooks` and its two tasks
  are removed.
- **`iglootools common check-plugin-shared`**, run as `lint-plugin-shared`,
  fails when the variable is missing, when `.claude/settings.json` enables the
  released plugin or runs a plugin hook script, or when a skill or agent under
  `.claude/` has the name of one of the plugin's.

### Rationale

- **The checkout is the plugin.** What common ships is what its sessions run,
  edits included, so a change to a hook or a skill is tried on the branch that
  makes it. A new hook needs nothing in common.
- **Per checkout.** `{{config_root}}` is the directory of the `mise.toml`, so a
  worktree loads its own branch, and so does an agent's worktree. mise already
  sets common's environment in every shell and task, so nothing new is
  installed.

Alternatives not pursued:

- **Generate the wiring, and copies of the skills and agents, under
  `.claude/`.** It extends what common did for one hook. But project skills do
  not substitute `${CLAUDE_PLUGIN_ROOT}`, the runbooks under `audit/` name it
  and the plugin's agent as `iglootools:auditor`, and project skills have no
  `iglootools:` namespace, so every copy would be a rewrite of the plugin's
  files, committed beside them and kept equal by a lint.
- **Declare the checkout as a directory marketplace in
  `.claude/settings.json`.** Such a plugin loads in place, but
  `claude plugin marketplace add` writes the directory as an absolute path,
  which is wrong on every other machine and in every worktree, and a relative
  one is not documented. Each checkout would also need its own
  `claude plugin install`, since installs are recorded per project path, and
  the marketplace's name, `iglootools-plugins`, is the one every project
  already registers from GitHub.
- **Keep `claude --plugin-dir .`, typed by hand.** It is the same loading, but
  forgotten in most sessions, which is the state this replaces.

### Consequences

- The variable reaches Claude Code only when it starts from a shell mise
  activates in the checkout. An editor that starts Claude Code without mise
  loads no plugin: `AGENTS.md` has the agent notice the missing indexes, say
  so, and read them by hand. `claude --plugin-dir .` covers such a session.
- A session open before this change loads the plugin once restarted from such
  a shell.
- `mise run lint-plugin-shared` cannot tell whether a given session loaded the
  plugin: it checks common's files, and `claude plugin list --json` shows
  `iglootools@inline` in a session that did.
- Retired if Claude Code lets a project's settings load a plugin from a
  directory relative to the project, in place and with no install.

## ADR-009 — Type-check with ty, every rule an error, instead of pyright

**Date:** 2026-12-16 **Status:** Accepted — supersedes ADR-002

### Context

ADR-002 kept pyright until ty reached a stable 1.0 with an answer to strict
mode's `match` exhaustiveness and unknown types. ty is at 1.4.0. Re-running
ADR-002's comparison (`uvx ty@1.4.0 check --error all`) on code that passes
pyright's strict mode:

| Project | Default rules | Every rule an error | Mostly |
|---|---|---|---|
| common | 12 | 65 | `truthiness-test-of-none-union` 33, `unsound-return` 14 |
| nbkp | 13 | 92 | `truthiness-test-of-none-union` 52, `unsound-return` 16 |
| photree | 8 | 47 | `truthiness-test-of-none-union` 17, `unsound-return` 12 |

Common's 65 were fixed before the switch (#281). Among them were real defects
that strict mode let through: a dataclass field named `merge` that shadowed
the `merge` module in its own annotation, two tests that read a context
manager's target after the block raised, and an `if value:` on an optional
string that took `""` for missing.

What strict mode checked, against ty 1.4 with every rule on:

| Strict-mode check | ty 1.4, every rule an error |
|---|---|
| values of unknown type | `unsound-return` and `unsound-assignment` report `Any` reaching a typed return or variable; an undeclared attribute still reads as possibly `Unknown` |
| a `match` that misses a case | `invalid-implicit-return` when the function then returns nothing; `assert_never` in a `case _` otherwise. Nothing reports a partial `match` that carries on |
| missing parameter or return annotations | none; ruff's `ANN` rules, already on |
| a `_private` name used from another module | none; ruff's `SLF001` covers attributes |
| a bare `list` or `dict` | `missing-type-argument` |
| a check or cast that cannot fail | `redundant-condition`, `redundant-condition-strict`, `redundant-cast` |
| a suppression no longer needed | `unused-ignore-comment` |

ty also reports what pyright does not: a truthiness test that mixes `None` with
`""` or `0`, an override without `@override`, a possibly unbound name, and
pydantic's frozen fields as read-only.

The official Claude Code marketplace has `pyright-lsp` and no ty plugin.

### Decision

- **ty replaces pyright** as `lint-types`, configured under `[tool.ty]` with
  every rule an error (`[tool.ty.rules] all = "error"`), warnings failing the
  run, `# type: ignore` ignored, the venv pinned, and the tests included, as
  python-tooling.md and ide.md describe. lint-setup checks it (`ty-config`).
- **A `match` on an enum or a union that handles every case ends in
  `case _ as unreachable: assert_never(unreachable)`**, which ty checks, where
  pyright's strict mode checked it unasked.
- **Common's marketplace ships a `ty-lsp` plugin**, which projects enable in
  place of `pyright-lsp`. It runs `ty server` from `PATH`, as `pyright-lsp`
  runs `pyright-langserver`.
- **VSCode recommends `astral-sh.ty`**, not Pylance, and turns the Python
  extension's language server off (`ty-extension`).
- **Adopting the release moves a project over**: its dev dependency, its
  `[tool.pyright]`, its VSCode files and its Claude plugin. The diagnostics ty
  reports, and the `# pyright: ignore` comments, are fixed by hand.

### Rationale

Every rule on, ty checks most of what strict mode did, and more in the places
where these projects had real bugs: `Any` from JSON, regexes and HTTP
responses flowing into typed code, and optional values tested by truthiness.
One type checker, one configuration and one suppression syntax then serve CI,
the editor and Claude, where pyright's settings, Pylance's and the command
line's could drift. ty is also an order of magnitude faster (0.25 s against
pyright's 4 s on nbkp), and installs as one binary from PyPI, with no Node
runtime.

Alternatives not pursued:

- **Keep pyright.** It keeps exhaustiveness checking for every `match`, but
  misses what ty found above, and ADR-002's condition for moving on is now
  mostly met.
- **Run both.** Two checkers double the suppressions, as ADR-002 found, and
  disagree on frozen pydantic fields.
- **Keep `pyright-lsp` for Claude only.** Claude would see pyright's
  diagnostics while CI runs ty, and every project would keep pyright and
  `[tool.pyright]` for that one use. Claude Code keeps one server per file
  extension, so the two plugins cannot run side by side.
- **Leave some of ty's opt-in rules off**, such as
  `truthiness-test-of-none-union`, which reports most of the findings. They
  found the bugs above; a line where `None` and `""` really mean the same can
  say so with `# ty: ignore[truthiness-test-of-none-union]`.

### Consequences

- A partial `match` that carries on after it is no longer reported unless it
  ends in `assert_never`. Reviews and audits have to look for it.
- nbkp and photree have their diagnostics to fix when they adopt the release,
  and their `# pyright: ignore` comments to remove or rewrite.
- ty-lsp needs `ty` on `PATH`: a session started outside a mise-activated
  shell, or in a project with no ty in its environment, has no language
  server. Whether one ty server keeps the venvs of several projects in one
  session apart is not yet confirmed.
- ty is younger than pyright and releases often. Its new rules arrive turned
  on, since `all = "error"` selects them: a ty upgrade fixes their findings in
  its own pull request, as a ruff upgrade does.

**Retire this** if ty stops reporting what this ADR relies on, or if a ty
plugin appears in the official marketplace: then switch the projects to it and
drop common's.

## ADR-010 — Generate the shared workflows' callers from templates in common

**Date:** 2026-12-16 **Status:** Accepted

### Context

Every project called the shared workflows from stubs it wrote by copying
another project's: `check-links.yml`, `renovate-mise-lock.yml`,
`uv-dependency-submission.yml`, and in nbkp and photree `release.yml` and
`demo.yml`. Only `adopt-common` wrote one, the dependency graph submission, and
only where it was missing. The copies drifted. Their comments said the same
thing in five ways, and two of them watched `**/uv.lock` and keyed their
concurrency on `github.sha` where the guidelines asked for `uv.lock` and the
`head_sha` expression. Nothing failed, since each copy was still valid.

### Decision

- **Common ships a template for each caller**, under
  `src/iglootools/githubworkflows/templates/`, and
  `iglootools github-workflows generate` writes the ones a project's files call
  for. It is the `workflows` generator, so `mise run gen` runs it and
  `lint-workflows` fails on a caller that differs.
- **What varies is read from the project**, not configured: the pin from
  `uv.lock`, or a local path in common; the mise version from the file itself,
  where Renovate moves it; which callers apply from the files tracked.
- **Two settings cover the rest.** `[tool.iglootools.demo] apt-packages` is the
  one value two projects set differently. `[tool.iglootools.workflows]
  hand-written` opts a caller out, as a documented exception.
- **`adopt-common` writes the callers as the release generates them**, which
  replaces its one-off addition of the dependency graph submission.
- **`preflight.yml`, `publish.yml` and `publish-test.yml` stay hand-written.**

### Rationale

- The callers hold no project logic: a template is the whole file, and a fix to
  one reaches every project with the release it adopts.
- Keeping the values Renovate moves where Renovate moves them means a Renovate
  pull request never fails `lint-workflows`, and needs no new custom manager.
- Taking the pin from `uv.lock` keeps the generator offline, and matches what
  `lint-common-pins` already trusts
  ([ADR-001](#adr-001--check-the-pins-on-common-offline-trusting-uvlock-and-iglootools_versions-name)).

Alternatives not pursued:

- **Generate `preflight.yml` too.** Its jobs differ in kind between projects:
  nbkp and photree split it into parallel Docker suites with a gathering job and
  install graphviz, the site runs a Nuxt build, network-infra runs one job.
  Settings for all of that would be a second workflow language.
- **Generate `publish.yml` and `publish-test.yml`.** They differ mostly in the
  PyPI project's name, but they pin third-party actions by SHA, which Renovate
  bumps, so the generator would have to keep each action's pin from the file as
  it keeps the mise version. Worth doing once a second difference appears; until
  then they stay the project's own, as trusted publishing already requires.
- **Pass the mise version as a setting.** It would need a Renovate custom
  manager for `pyproject.toml`, and would duplicate the version every other
  workflow pins.

### Consequences

- A caller's comments are now common's. A project that needs to say something
  more lists the caller as hand-written.
- A project that wants no link checker, such as a site whose pages are mostly
  external links, lists `check-links.yml` as hand-written; otherwise the
  generator adds it.
- `adopt-common` refuses to drop the system packages a `demo.yml` passes: until
  `[tool.iglootools.demo] apt-packages` names them, the caller is left as it is,
  and `lint-workflows` fails the adoption's pull request, saying what to set.

## ADR-011 — Wire the plugin's hooks in common's project settings, not through CLAUDE_CODE_PLUGIN_DIRS

**Date:** 2026-12-17 **Status:** Accepted; ADR-012 replaces its decision on the
skills

### Context

[ADR-008](#adr-008--load-the-plugin-from-the-working-tree-in-commons-own-sessions)
loaded the plugin from the checkout through `CLAUDE_CODE_PLUGIN_DIRS`, which
mise sets. Claude Code reads that variable only from the environment of its
own process. The VS Code extension starts Claude Code with the editor's
environment, which mise has not set unless VS Code was opened from a shell mise
activates. So in VS Code, common's sessions started with no plugin at all: no
indexes, no hooks, no skills. Making it work needed a process wrapper, a
terminal, or launching the editor a certain way, and nothing should be needed
to work on common from any client.

Two other ways were tried and fail:

- **`env` in `.claude/settings.json`** does not load the plugin: with the
  variable set there and not in the environment, `claude plugin list` does not
  list it.
- **A directory marketplace** installs a copy of the plugin into Claude Code's
  cache, at the version it had then, so it does not follow the branch.

### Decision

- **Common's `.claude/settings.json` wires the plugin's hooks again**, each
  running the script from `${CLAUDE_PROJECT_DIR}`, generated from
  `hooks/hooks.json` by `mise run project-hooks` and checked by
  `lint-project-hooks`, as before ADR-008.
- **The `SessionStart` hook is wired too**: `load-guideline-indexes.sh` falls
  back to the project directory when `CLAUDE_PLUGIN_ROOT` is unset, as the other
  hooks already do. Common's sessions get the indexes from the working tree the
  way every other project gets them, and `AGENTS.md` no longer has the agent
  read them by hand.
- **`CLAUDE_CODE_PLUGIN_DIRS` and `lint-plugin-shared` are removed.**
- **The skills and the auditor agent load with `claude --plugin-dir .`**, for
  a session that runs them or changes them. `remind-audit-pr.sh` stays unwired,
  since it points at a skill a plain session does not have.

### Rationale

- **Settings files reach every client.** Each client reads
  `.claude/settings.json` the same way, so the hooks run in the terminal, in
  VS Code and in any other editor without setup.
- **The hooks run from the working tree**, so the branch's indexes and
  reminders are what the session sees, which is what ADR-008 was for.
- **The skills are the part that cannot be wired.** Project skills do not
  substitute `${CLAUDE_PLUGIN_ROOT}` and have no `iglootools:` namespace, as
  ADR-008 found. They are run on demand, so typing `--plugin-dir .` for them is
  a small price.

### Consequences

- A new plugin hook fails `project-hooks` until `WIRED_IN_PROJECT` in
  `src/iglootools/common/hooks.py` says whether common wires it.
- Under `claude --plugin-dir .`, the hooks run twice, once from the plugin and
  once from the project, so the indexes are in context twice.
- Common does not enable the released plugin, for ADR-008's reasons.

## ADR-012 — Copy the plugin's skills and agents into common's .claude/

**Date:** 2026-12-17 **Status:** Accepted

### Context

[ADR-011](#adr-011--wire-the-plugins-hooks-in-commons-project-settings-not-through-claude_code_plugin_dirs)
left the audit skills and the auditor agent to `claude --plugin-dir .`, so a
normal session in common had none of them. The reasons ADR-008 gave against
copying them were what only a plugin resolves: `${CLAUDE_PLUGIN_ROOT}`, which
project skills do not fill in, and the `iglootools:` namespace, which project
skills and agents do not have. Both appear in a few known places: the skills,
the auditor agent, and the two runbooks under `audit/`.

### Decision

- **`iglootools common project-skills`, run as `mise run project-skills`**,
  copies every file of `skills/`, `agents/` and `audit/` into `.claude/`. It
  writes `${CLAUDE_PLUGIN_ROOT}/audit/` as `.claude/audit/` and any other plugin
  path as a path from the repository root, and drops `iglootools:` from the
  plugin's own skill and agent names.
- **Each copy names its source in a comment.** `lint-project-skills` fails on a
  copy that differs from what the generator writes, and on one whose source is
  gone; the generator removes the latter.
- **The generator refuses** a copy that would still name `CLAUDE_PLUGIN_ROOT` or
  an `iglootools:` name, and a copy that would replace a file common wrote by
  hand.

### Rationale

- **Every session in common has the audits**, from any client, as the branch
  has them, which is what ADR-008 wanted from loading the plugin.
- **The rewrite is small and checked.** It covers two patterns, and anything
  else only the plugin resolves stops the generator instead of reaching a copy.

### Consequences

- The skills are `/audit-pr`, `/audit-pr-stack` and `/audit-full` in common, and
  `/iglootools:audit-pr` and so on elsewhere.
- Six generated files are committed under `.claude/`, and a change to a skill
  shows twice in a diff.
- `claude --plugin-dir .` is needed only to try the plugin as other projects
  load it.

## ADR-013 — Fix in every adoption what has one right result

**Date:** 2026-12-24 **Status:** Accepted

### Context

`adopt-common` moved the pins, renamed the commands a release renamed, and
wrote a few files the release generates. When a release added a rule, the
projects were changed by hand, on the adoption's branch: the 14-day hold in
6.1.0 took the same lines in four projects, and so did the linter's rename in
6.0.0. `lint-setup` already knew most of those lines, since it reports a
setting with the value it should have.

### Decision

- **What has one right result is fixed by a command, and the rest is left to a
  person or an agent.** A result is the only right one when the release and the
  project's files settle it: a setting's value, an entry a list must hold.
- **A finding of `lint-setup` carries its fix, as a value.** `lint-setup --fix`
  makes them all, and `adopt-common` makes the same ones in its pull request.
- **An ignore comment that silences a finding silences its fix**, so a
  documented exception survives every adoption.
- **Every rule is listed as fixed, or as left with the reason**
  (`projectsetup/fixability.py`), and a test fails on a rule that is in neither
  list. A finding is left when it depends on how the project is built, asks for
  a written reason, needs a version looked up, or would delete what someone
  wrote.
- **A fix is made even when its consequences are not known**, such as a ruff
  setting that brings new findings in the code: the pull request then fails, and
  a person takes it from there.

### Rationale

- The fix is written once, beside the rule, and reaches every project with the
  release that brings the rule.
- Carrying the fix on the finding, rather than in a second table of settings,
  leaves no way for the check and the fix to disagree.
- **Each edit is checked**: the TOML or JSON is read back, and must hold what it
  held plus the change, or the file is left as it was. tomlkit edits the TOML,
  since tomllib only reads; JSON with comments and two YAML files have small
  editors of their own.

Alternatives not pursued:

- **Write whole files from templates**, as the generated workflows are. Every
  project adds settings of its own to `pyproject.toml` and `mise.toml`, with the
  comments explaining them, which a template would drop.
- **Fix only what a release changed.** It needs a migration written per
  release, and a project that skipped one would miss it.

### Consequences

- A new setup rule comes with its fix, or with the reason it has none.
- A key a fix adds has no comment saying why; the rule's message cites the
  guideline.
- `iglootools` depends on tomlkit, in every project that installs it.

## ADR-014 — Run commands, not mise tasks, in every project

**Date:** 2026-12-30 **Status:** Accepted — superseded in part by ADR-015, which
removes the generated tasks

### Context

iglootools worked on a project through the names of its mise tasks. CI ran
`ci-*` tasks, which the workflow lint recognised by that prefix; a project's own
lint or generator joined a family by listing its task in
`[tool.iglootools.tasks]`; `workspace lint` ran each project's `lint` task; and
adopting a release ended with its `gen` and `fmt` tasks. So each project had to
define some fifteen tasks under agreed names, most of them one line calling
iglootools, and `lint-setup` had rules for a task that was missing, misnamed or
not reached from another.

### Decision

- **iglootools runs commands, its own and the project's.** CI, the workspace
  commands and an adoption call `iglootools repo …`, the release the project
  locks.
- **What only one project does is declared as a command**, under
  `[tool.iglootools.commands.<family>.<name>]`: the program to run, usually
  `iglootools-<project>`, and a description. The families are those of the
  checks, `demo`, which runs before a recording, and `clean`.
- **mise tasks are a shorthand a project may have or not.** `repo mise-tasks`
  still generates one per check, and keeps the block up to date in a project
  that has it.
- **mise still installs the tools and the environment.** A command run from
  outside a project goes through `mise exec`, which does both first.

### Rationale

- A command's name is declared or is iglootools' own, so nothing depends on two
  projects spelling a task the same way.
- What a workflow runs is what it does: the lint reads `iglootools repo
  preflight` instead of trusting a task called `ci-preflight` to run it.
- The generator and its lint come from one declaration, since the lint is the
  command with `--check`.

Alternatives not pursued:

- **Find the project's own commands by asking `iglootools-<project>` for
  them.** It would need a protocol between the two, and a project whose own step
  is `pnpm build` has no such command line.
- **Keep the tasks, generated in every project.** The names would still be what
  iglootools calls, so a project could not go without them.

### Consequences

- `[tool.iglootools.tasks]` is refused as an unknown setting, and the `ci-*`
  tasks do nothing for iglootools: each project moves them once.
- `mise run` installed the dependencies before each task. A command run by hand
  with `uv run --no-sync` does not, so a new worktree needs
  `mise deps install` first, and a workflow job a step for it.
- `repo run` and `workspace run` still run a mise task, the one a person names.

## ADR-015 — Give no mise task to what is one iglootools command

**Date:** 2026-12-31 **Status:** Accepted — supersedes ADR-014's generated tasks

### Context

ADR-014 made every caller run `iglootools` commands, and left the mise tasks as
a shorthand a project may have. Every project had them: about 40 to 55 generated
tasks, each running one `iglootools` command, and a few written by hand that did
the same. Nothing called them. Each release regenerated them, with the table of
the task reference that lists them, and the documents were split between
`mise run lint-types` and `iglootools repo checks lint types`.

### Decision

- **A mise task is for what is not one command of `iglootools` or
  `iglootools-<project>`**: another tool, several commands, or a command given
  what only the project knows, such as the files of a host.
- **`repo checks mise-tasks` is removed**, with its lint and the step of an
  adoption that updated the block.
- **The documents give the commands.**

### Rationale

- One name for each thing: what a person types is what CI runs and what the
  documents, `--help` and a failed check say.
- `mise run` installed the dependencies before the task. `repo checks` already
  refuses to run on dependencies that are out of date, and names the fix, so
  nothing runs on a stale environment without a word.

Alternatives not pursued:

- **Keep the generator for a project that wants it.** None would be left using
  it, and an unused option still has to be tested and explained.
- **Keep a handful of short tasks, such as `lint` and `preflight`.** Which ones
  deserve it is a question with no answer, and the documents would again give
  two names. A person who wants a shorter one has shell aliases.

### Consequences

- The commands are longer to type.
- `workspace project run` no longer builds every project, or previews Renovate
  in each: those commands run in one project at a time.
- A project that still has the block keeps tasks that work, except `mise-tasks`
  and `lint-mise-tasks`. Delete the block by hand.
