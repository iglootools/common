# Coding Guidelines

The rules for writing code in any language in an iglootools project. Read it
before any code change.
[python.md](python.md) gives the Python form of these rules,
[cli.md](cli.md) the rules for a command-line interface, and
[git.md](git.md) how the change is committed.

<!-- toc -->
**On this page**

- [Structure](#structure)
  - [Keep functions short, at one level of abstraction](#keep-functions-short-at-one-level-of-abstraction)
  - [Keep cohesion high and coupling low, at every level](#keep-cohesion-high-and-coupling-low-at-every-level)
  - [Keep riskier changes structurally apart](#keep-riskier-changes-structurally-apart)
  - [Enforce with a tool what a tool can check](#enforce-with-a-tool-what-a-tool-can-check)
- [The Core and Its Edges](#the-core-and-its-edges)
  - [Prefer pure functions and immutable data](#prefer-pure-functions-and-immutable-data)
  - [Pass the clock, the environment and configuration in](#pass-the-clock-the-environment-and-configuration-in)
  - [Return data from the core, and render it at the edge](#return-data-from-the-core-and-render-it-at-the-edge)
  - [Decide a plan, then carry it out](#decide-a-plan-then-carry-it-out)
  - [Escape interpolated text, or keep it apart from markup](#escape-interpolated-text-or-keep-it-apart-from-markup)
- [Errors](#errors)
  - [Surface every error; never swallow one](#surface-every-error-never-swallow-one)
  - [Return the errors a caller is expected to handle, and raise the rest](#return-the-errors-a-caller-is-expected-to-handle-and-raise-the-rest)
  - [Raise or return the most specific error that describes the condition](#raise-or-return-the-most-specific-error-that-describes-the-condition)
  - [Give an error every diagnostic needed to handle and report it](#give-an-error-every-diagnostic-needed-to-handle-and-report-it)
  - [Treat a file that exists but cannot be read as an error, never as absent](#treat-a-file-that-exists-but-cannot-be-read-as-an-error-never-as-absent)
- [Failure and Recovery](#failure-and-recovery)
  - [Bound every network operation with a timeout, and retry only where the context calls for it](#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it)
  - [Make operations idempotent, and leave state consistent when one fails partway](#make-operations-idempotent-and-leave-state-consistent-when-one-fails-partway)
  - [Mark a batch in progress, and offer the command that recovers it](#mark-a-batch-in-progress-and-offer-the-command-that-recovers-it)
- [Encoding](#encoding)
  - [Use UTF-8 and UTC everywhere](#use-utf-8-and-utc-everywhere)
- [Security](#security)
  - [Never store a secret in cleartext; keep it in the environment's secret store](#never-store-a-secret-in-cleartext-keep-it-in-the-environments-secret-store)
  - [Keep secrets out of logs, output and history](#keep-secrets-out-of-logs-output-and-history)
- [Testability](#testability)
  - [Give every new behaviour a test](#give-every-new-behaviour-a-test)
  - [Control what a test needs with a decider, a fake or a cheap real resource](#control-what-a-test-needs-with-a-decider-a-fake-or-a-cheap-real-resource)
  - [Patch only in the three documented cases, and list each one](#patch-only-in-the-three-documented-cases-and-list-each-one)
- [Code Comments](#code-comments)
  - [Comment why, never what](#comment-why-never-what)
  - [Document every public module, class and function](#document-every-public-module-class-and-function)
- [Naming](#naming)
  - [Name from the domain's vocabulary, then the surface's conventions](#name-from-the-domains-vocabulary-then-the-surfaces-conventions)
- [Version Management](#version-management)
  - [Pin or lock every dependency, and have CI assert the lock](#pin-or-lock-every-dependency-and-have-ci-assert-the-lock)
<!-- tocstop -->

## Structure

### Keep functions short, at one level of abstraction

Extract named helpers when a function grows beyond ~30 lines or handles several
concerns (scanning, processing and persisting), so it reads as an outline.

**Why:** a long procedure makes the reader rebuild the outline.

### Keep cohesion high and coupling low, at every level

Each function, class, module and package owns one slice, grouped by what changes
together, behind a narrow interface.

**Why:** a typical change lands in one place instead of fanning out. See
[High cohesion, low coupling](../philosophy.md#high-cohesion-low-coupling--at-every-boundary).

- Group by domain first, technical layer second: `album/cli/`, not
  `cli/album.py`. A layer-first tree spreads every feature across every package.
- Expose what callers need, and never reach into another module's internals.
- Keep dependencies one-way and acyclic: two modules that import each other are
  one module split in the wrong place.
- Abstract only a concept the domain has. A change that routinely touches many
  modules means the boundaries are wrong: move them.

### Keep riskier changes structurally apart

Read models and projections apart from commands and event schemas; destructive
operations behind an explicit opt-in.

**Why:** review effort follows the risk: a wrong view is rebuilt, a wrong event
is permanent. See
[Practices that help agents](../philosophy.md#practices-that-are-good-on-their-own-and-help-agents).

### Enforce with a tool what a tool can check

A compiler, type checker, linter, import contract or test, rather than prose.

**Why:** a tool rejects the mistake when it is made; prose works only if read.

## The Core and Its Edges

The core decides with pure functions, and reads and writes the domain's own
data, local or remote (files, git, a remote host, a web API), through what it is
given. The edges read ambient state (the clock, the environment, configuration,
the platform, the current directory, the user), pass it in, and word the
results. A command line splits its edge and its core into the layers
[cli.md › Layers](cli.md#layers) names.

### Prefer pure functions and immutable data

Mutate only where it genuinely simplifies the logic.

**Why:** side effects stay at the edges.
See [Functional style preferred](../philosophy.md#functional-style-preferred).

### Pass the clock, the environment and configuration in

Core logic never reads ambient state: the clock, environment variables,
configuration files, the platform, the current directory. Entry points read it
and pass the values in; tests pass their own.

**Why:** a function that reads ambient state behaves differently on each
machine and at each moment, and cannot be tested for a given one without
patching.

- Configuration is read and validated once, at the entry point, into a value
  the core takes as a parameter.
- Where a parameter would burden every caller, make it a seam that defaults to
  the real value (`platform: str = sys.platform`), which tests pass explicitly.

### Return data from the core, and render it at the edge

Results and errors leave the core as values (records, paths, counts, an error
kind with its fields), never as prose. Wording, colours, relative paths,
indentation and escaping are chosen where the data is presented.

**Why:** the same value prints, exports to CSV or is asserted on, and tests do
not break when a message is reworded.
See [Presentation at the edges](../philosophy.md#presentation-at-the-edges).

- **No field holds a sentence.** A `reason`, `detail` or `problem` is a kind
  with its fields, and never names a command-line option: the edge words it,
  and suggests the option.
- **Branch on a kind, never on text.** Code that compares a message to decide
  what to do next breaks when the message is reworded.
- **An error caught and passed on keeps its kind and fields**, never folded
  into a string.
- **Progress reaches the edge as values**, as
  [cli.md › Report progress](cli.md#report-progress-from-the-core-through-callbacks-and-draw-it-at-the-edge)
  asks.
- **Tests assert on kinds and fields**, never on the wording.
- **Text from another program or library is data**, such as a tool's standard
  error or a third-party exception's message: keep it in a field of its own
  (`stderr`), or keep the exception as the cause, and print it as it is at the
  edge.
- **Where the language requires an error to have a message**, as JavaScript's
  `Error` and Python's `__str__` do, make it a plain fallback built from the
  kind and fields, for logs and tracebacks. The edge never shows it to a user.
- Formatting helpers return unindented lines; the call site indents.

### Decide a plan, then carry it out

An operation that changes data first gets a plan from a pure decider: the steps
it will take, each a typed value with its inputs. It then carries out the steps
and returns the plan with each step's outcome. A dry run stops once it has the
plan, and returns it.

**Why:** a dry run then shows what the real run would do, because both come from
the same plan, and the decision is tested with plain values. A `dry_run` flag
passed down to every step leaves each one to decide for itself, and a step that
forgets the flag changes data on a dry run.

- **`dry_run` stops where the plan is made**, and never reaches the code that
  carries out a step. The CLI, the output modules and the handler know it, the
  loop that walks the plans included: it chooses between carrying out each step
  and running its preview, and labels the results as a dry run's.
- **A dry run returns the plan, or the result the plan predicts**: the same
  value a real run returns, built from the plan without carrying it out, so the
  edge renders both alike.
- **A plan a
  [batch marker](#mark-a-batch-in-progress-and-offer-the-command-that-recovers-it)
  stores serializes**, to JSON for instance, so recovery reads it back. A plan
  that only lives in the process may hold domain objects, such as a loaded
  album or an index.
- **A decider that can refuse returns the refusal as a value**, typed as a union
  with the plan (`Plan | Refusal`), when the refusal is a finding the edge
  reports; it raises when the refusal is an error.
- **A plan holds values, not sentences**: the edge words its steps, "Would …"
  included
  ([cli.md › `--dry-run`](cli.md#offer---dry-run-on-every-command-that-changes-data-or-runs-long)).
- **A dry run may run a step's own read-only preview**, such as
  `rsync --dry-run`, which reports what the step would change and changes
  nothing. The plan still decides which steps run. The preview's own option,
  such as rsync's `--dry-run`, is an input of that step, not `dry_run` passed
  down.
- **A serialized plan holds no exception objects**: a caught error goes into it
  as its kind and fields. A plan or result used only in the process may keep the
  exception itself.
- **When every step either succeeds or raises**, the result holds the plan
  alone: the first failure ends the run as an error, and there is no outcome per
  step to record.
- **A step's outcome is a value of its own**, paired with its step, so the plan
  stays what was decided, as the marker and the dry run showed it.
- An operation that only reads, or takes one step, needs no plan. Nor does a
  batch whose items each take one step and that recovers by running again, such
  as cloning every repository of a workspace.

### Escape interpolated text, or keep it apart from markup

Text from users or the filesystem is escaped for the language it lands in
(terminal markup, HTML, Markdown, shell, CSV, SQL), or passed through an API
that keeps data apart: an argument list for a command, never a string; a
parameterized query; a plain-text print.

**Why:** unescaped text fails silently, losing characters or changing meaning
for the inputs nobody tested.

## Errors

### Surface every error; never swallow one

Validate inputs and configuration early, and let every failure reach someone
who sees it. Catch an error only to handle it with a defined outcome, to
translate it into a more specific one, or to report it at the
[edge](cli.md#report-errors-and-choose-the-exit-code-only-at-the-cli-edge).

**Why:** a silent failure surfaces later, far from its cause. See
[Errors as first-class values](../philosophy.md#errors-as-first-class-values).

- Catching an error and carrying on with a default, an empty result or only a
  log line swallows it, unless that default is the documented outcome for the
  case, such as a missing optional file.
- Catch the narrowest error the handling applies to, never every error.

### Return the errors a caller is expected to handle, and raise the rest

What a failure is decides how it leaves a function:

| Failure | Example | Leaves the function |
|---|---|---|
| A domain error: an expected outcome the caller handles | the album does not exist, the volume is locked, the configuration is invalid | returned as a value (`Either` in Scala, `Result` in Rust) where the language has an idiom for one, raised otherwise |
| A broken invariant or inconsistent state: a bug to fix, not to handle | an impossible enum value, an index that disagrees with its files | raised |
| A failed I/O or network operation | a timeout, a refused connection, a full disk | raised |

**Why:** a returned error is in the signature, so the type checker makes the
caller handle it. A bug halts rather than being handled. The caller of a
failed I/O operation can only retry or give up.

- Where the protocol tells the caller what to do, such as an HTTP 404 meaning
  not found or a `Retry-After`, the I/O layer turns the failure into a domain
  error.
- Python raises all three:
  [python.md › Raise every error](python.md#raise-every-error-and-handle-every-kind-a-caller-catches).

### Raise or return the most specific error that describes the condition

Give each condition that a caller or a user tells apart an error of its own.
Never use a generic one, such as a bare `Exception`, a string, or one HTTP
status for every failure.

**Why:** a caller handles only what it can tell apart, and a generic error makes
it parse the message. See
[Task-driven interfaces](../philosophy.md#task-driven-interfaces-not-crud).

### Give an error every diagnostic needed to handle and report it

An error carries, as fields: what failed, the inputs and identifiers it failed
on (the path, the volume, the command with its exit status and stderr), the
underlying cause, and how to fix it where that is known. An error that wraps
another keeps the original as its cause.

**Why:** the code that handles the error, the message the user reads and the
person debugging it have only what the error carries. A dropped cause turns a
precise failure into a guess.

- The fields are data, worded at the edge
  ([Return data from the core](#return-data-from-the-core-and-render-it-at-the-edge)).
- The Python form of keeping the cause is
  [python.md › Chain the exceptions you translate](python.md#catch-only-the-exceptions-you-handle-and-chain-the-ones-you-translate).

### Treat a file that exists but cannot be read as an error, never as absent

Report a file as missing only when it does not exist. One that exists but is
empty, truncated or invalid raises an error that says so.

**Why:** code that treats a corrupt file as absent recreates it with fresh
values, silently orphaning whatever referred to the old ones, as photree learned
when a truncated `album.yaml` lost its album ID.

## Failure and Recovery

### Bound every network operation with a timeout, and retry only where the context calls for it

Give every call that leaves the process over a network a timeout: an HTTP
request, a database query, a command run over SSH. Retry a failed call only
where a retry is both safe and useful in that context.

**Why:** a call without a timeout hangs for as long as the other side does. A
blind retry repeats a change that was not idempotent, or adds load to a service
that is already failing. See
[Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems).

- Retry only a transient failure, such as a timeout, a refused connection, a 429
  or a 503, and only for an idempotent operation.
- Bound the retries in count or in total time, and back off between them, with
  jitter.
- Retry in one layer only, because retries at every layer multiply.
- An interactive command may instead report the failure at once and let the
  user run it again.

### Make operations idempotent, and leave state consistent when one fails partway

Write an operation so that running it twice, or again after it failed, gives the
result of running it once. Order its steps so that a failure at any point leaves
state consistent, or in a state that the next run brings back to consistent.

**Why:** a failure partway through is the normal case, and an idempotent
operation recovers by running again, with no cleanup by hand. See
[Make processing idempotent](../philosophy.md#event-driven-append-only-replayable).

- Replace a file by writing a temporary file in the same directory and renaming
  it over the original, never by rewriting it in place.
- Create what is referred to before what refers to it, and delete in the
  reverse order.
- Where a step cannot be made idempotent, record that it ran before moving on,
  and check the record on the next run.

### Mark a batch in progress, and offer the command that recovers it

Before a batch makes its first change, write a marker recording its plan, and
remove the marker only once every change is in place. While a marker exists,
every command that would take the half-done state for real refuses and names
the command that recovers it, which completes the batch or reverts it.

**Why:** a batch can still fail partway (a full disk, Ctrl-C, a crash) after
[every check passed](cli.md#check-every-item-of-a-batch-before-changing-any).
Without a marker, the next command cannot tell a half-done batch from a finished
one, and acts on missing files as if the user had deleted them.

- **The marker holds the plan**: the operation, its inputs and its steps, as
  the core [decided them](#decide-a-plan-then-carry-it-out).
  Recovery needs the plan to finish or undo the work. An empty file would only
  block.
- **It lives in the tool's own metadata directory**, such as photree's
  `.photree/`, never among the user's files, and is written to a temporary file
  renamed into place
  ([above](#make-operations-idempotent-and-leave-state-consistent-when-one-fails-partway)),
  so an interruption never leaves half a marker.
- **Recovery completes the batch by default**, since that is what the user
  asked for. It reverts instead when completing cannot work, such as when an
  input is gone, or when the user asks it to with an option. It has `--dry-run`,
  and an interrupted recovery runs again from the same marker.
- **A batch that is idempotent** recovers by running again: the recovery
  command can be the batch itself, and the marker still blocks the other
  commands until it finishes.
- **The refusal holds even with `--force`**: the files missing from a half-done
  batch were never written, not deleted, and forcing a command through would
  act on that difference.
- **The check command lists unfinished batches**
  ([cli.md](cli.md#provide-preflight-checks-and-troubleshooting-commands)).
- photree does part of this: `album refresh` marks a directory incomplete in
  `.photree/incomplete/` until every file is in place, and `album fix
  --rm-upstream` refuses a marked one, even with `--force`. Its marks record
  only which directory is incomplete, enough because a refresh rebuilds it
  from scratch.

## Encoding

### Use UTF-8 and UTC everywhere

Read and write text as UTF-8, naming the encoding rather than relying on the
platform's default, and store and compare times in UTC.

**Why:** a default encoding differs between machines, and local times are
ambiguous.

## Security

### Never store a secret in cleartext; keep it in the environment's secret store

A tool never writes a password, token or key in cleartext: not in its code,
its configuration, a file it creates, or its output. It keeps each secret in
the store its environment provides, and its configuration holds only the
secret's name.

| Where the tool runs | Secret store |
|---|---|
| On AWS | AWS Secrets Manager, or an SSM Parameter Store `SecureString` |
| On a desktop or a laptop | the system keyring (macOS Keychain, Secret Service, Windows Credential Manager), through [keyring](https://github.com/jaraco/keyring) in Python |
| In GitHub Actions | Actions secrets, or no stored secret at all where OIDC replaces it ([pypi-publishing.md](../project-setup/pypi-publishing.md#publish-with-trusted-publishing-never-an-api-token)) |

**Why:** a cleartext secret is copied by every backup, sync and `cat` of the
file, and leaks without anything failing. A secret store encrypts it, controls
who reads it, and records and rotates access. See
[Security as a default](../philosophy.md#security-as-a-default-not-a-phase).

- Read a secret the user types at a hidden prompt, and store it at once. Never
  take one as a command-line argument: `ps` shows it to other users, and the
  shell keeps it in its history.
- An error or a log line names the secret, never its value, as
  [Keep secrets out of logs, output and history](#keep-secrets-out-of-logs-output-and-history)
  describes.
- ruff's `S105`, `S106` and `S107` flag a password written in the code.

### Keep secrets out of logs, output and history

A secret's value appears only where it is used: in the call to the service that
needs it. It never appears in a log line, an error, command output, a trace, a
test snapshot, a CI log, a commit, an issue or a pull request. Where code
handles a value that may hold one, it redacts it before the value leaves.

**Why:** logs and output are copied, kept and shared far more widely than the
secret store: to a terminal scrollback, a CI log anyone with read access can
open, a bug report, an agent's transcript. A secret that reaches one of them
has leaked, and nothing fails when it does. See
[Security as a default](../philosophy.md#security-as-a-default-not-a-phase).
Never acceptable.

- **Hold a secret in a type that hides it**, such as pydantic's `SecretStr` in
  Python, whose `repr` and `str` print `**********`. Unwrap it only in the call
  that sends it.
- **Redact what may carry one before logging it**: an `Authorization` or
  `Cookie` header, a URL's user info and its token query parameters, a
  command's arguments, a configuration dump, the environment. Name the secret,
  or print `***`, never its value or a prefix of it.
- **Pass a secret to a child process through its environment or standard
  input**, never as an argument: `ps` shows arguments to every user, and a
  failed command's error prints them. Never run `set -x` around one.
- **In GitHub Actions, keep it in a secret**, which the logs mask, and mask a
  value derived from one with `::add-mask::` before printing anything.
- **Never hand one to a tool that keeps a transcript**, a coding agent
  included: do not paste a token into a prompt, an issue or a pull request, or
  print a credentials file in an agent's session. Let the tool read it from the
  secret store, as the person would.
- **A leaked secret is rotated at once.** Deleting the line or rewriting the
  history does not undo the leak, since logs, caches and clones keep it.
- GitHub's secret scanning and push protection, which
  `iglootools repo github-settings` turns on in every repository, refuse a push
  that holds a known kind of token, and report one already pushed.

## Testability

### Give every new behaviour a test

Put it in the suite the project's testing strategy assigns.

**Why:** a behaviour no test covers can break in any later change without
anything failing.

### Control what a test needs with a decider, a fake or a cheap real resource

Use the first that fits:

1. **A decider**: the decision as a pure function over plain values (what to
   report, which exit code), tested with plain values; a few wiring tests cover
   the code that gathers its inputs and acts on its answer.
2. **An injected dependency**: a parameter defaulting to the real implementation
   (command runner, clock, environment, tool locator), given a fake in the test.
   Keep the fakes in one shared test module, and pass real values, not
   stand-ins: a real result, a real model, a config file under the test's
   temporary directory.
3. **A cheap real resource**: a child process, a temporary directory, an
   in-process server.

**Why:** a patched test is tied to where the code looks a name up: it passes
against code that no longer calls it, and breaks on a refactor of the lookup.

### Patch only in the three documented cases, and list each one

(a) a third-party boundary the project wraps, when a real instance needs
infrastructure the test cannot have; (b) a fault no real resource can produce
where the test needs it; (c) process-global state to isolate from the
developer's machine, such as a home directory.

**Why:** an enforced list keeps each patch an exception, not a precedent.

- The project's `docs/guidelines.md` lists each patch in a table under Tests:
  file, what it replaces, category, why, what would retire it. A tool enforces
  the list, so a new patch fails the build until removed or listed.
- Patches already in place on adoption are listed as **pending**: the guard
  stops new ones on day one, and the table is the work left.
- A test never touches the developer's real environment: a user-level secret
  store, config or SSH configuration. Choose a test backend once for the suite,
  or pass the path in.
- That includes the repository the suite runs from. A suite that runs git
  clears the variables pointing git at a repository (`GIT_DIR` and the rest)
  before its first test: `git rebase --exec` in a worktree, and git hooks, set
  them, and they override the directory a test runs git in. The Python setup is
  [python-tooling.md › Run the tests apart from the repository that starts them](../project-setup/python-tooling.md#run-the-tests-apart-from-the-repository-that-starts-them).

## Code Comments

### Comment why, never what

A comment holds what the code cannot say: why the obvious implementation lost,
an outside constraint (a tool's bug, a spec, a platform quirk), a trade-off and
its rejected alternative, an unchecked invariant, what retires a workaround.

**Why:** names and types already say what the code does, and a comment repeating
them drifts without failing anything. See
[Document the why, not the what](../philosophy.md#document-the-why-not-the-what).

- Keep usage hints: how to run the code
  (`gh workflow run check-links.yml --ref <branch>` atop a workflow).
- When code seems to need a "what" comment, rename, extract a helper, name a
  constant or tighten a type instead, and delete the comment. That includes a
  banner repeating function names.
- Docstrings, Scaladoc and JSDoc are documentation, not comments: see
  [Document every public module, class and function](#document-every-public-module-class-and-function).
- Delete commented-out code. Update or remove a comment in the edit that changes
  its reasoning: a wrong comment is worse than none.

### Document every public module, class and function

Give each a doc comment in the language's own form (a Python docstring,
Scaladoc, JSDoc) saying what it does or holds, for a reader who sees only that:
the purpose, what a function returns, and what the signature does not say
(units, ownership, errors raised, side effects). Tests are exempt: a test's name
says what it checks.

**Why:** doc comments are what the editor shows on hover, what generated API
documentation and CLI help are made of, and what a caller reads instead of the
body. Unlike a comment inside the code, saying what is their job.

- Lead with a one-line summary in the imperative ("Return the status table…"),
  then a blank line and any detail.
- Give the why in the doc comment when it helps whoever calls the code: why it
  refuses a case, retries or takes a lock, or the outside constraint that shapes
  its behaviour. A why that concerns only one line of the implementation goes in
  a comment beside that line.

## Naming

### Name from the domain's vocabulary, then the surface's conventions

The Python layer is in [python.md](python.md#naming).

**Why:** a name the reader already knows needs no lookup.
See [Name things precisely](../philosophy.md#name-things-precisely).

- **kebab-case on every surface a user types**: commands, sub-commands, long
  options, configuration keys, user-defined slugs, mise tasks, files in `docs/`.
- **A duration** uses the language's duration type, or ends with its unit
  (`timeout_seconds`).
- **Abbreviate only what the domain abbreviates**, listed in the project's
  `docs/domain.md` glossary (`ms` for media source, `src`/`dst`).

## Version Management

### Pin or lock every dependency, and have CI assert the lock

Pin an exact version (`mise use --pin uv@<version>`) or commit a lock file
(`uv.lock`, `mise.lock`), and fail CI when the environment would differ from it,
as
[python-tooling.md](../project-setup/python-tooling.md#assert-the-lock-in-ci-with-uv_locked1-and-in-lint-with-uv-lock---check)
does for uv.

**Why:** a lock nothing asserts drifts, and the build stops being reproducible.
See [Reproducible environments](../philosophy.md#reproducible-environments).

- Give every pin an updater: a pin nothing reads rots silently, as
  [`build-constraint-dependencies`](../project-setup/python-tooling.md#pin-the-build-backend-explicitly)
  would without its custom manager.
