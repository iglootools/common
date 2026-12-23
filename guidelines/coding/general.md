# Coding Guidelines

The rules for writing code in any language in an iglootools project. Read it
before any code change.
[python.md](python.md) gives the Python form of these rules,
[cli.md](cli.md) the rules for a command-line interface,
[testing.md](testing.md) how the code is tested, and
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
- [Code Comments](#code-comments)
  - [Comment why, never what](#comment-why-never-what)
  - [Move a long explanation to the technical documents, and link to it](#move-a-long-explanation-to-the-technical-documents-and-link-to-it)
  - [Document every public module, class and function](#document-every-public-module-class-and-function)
- [Naming](#naming)
  - [Name from the domain's vocabulary, then the surface's conventions](#name-from-the-domains-vocabulary-then-the-surfaces-conventions)
<!-- tocstop -->

## Structure

### Keep functions short, at one level of abstraction

Extract named helpers when a function grows beyond ~30 lines or handles several
concerns (scanning, processing and persisting), so it reads as an outline.

**Why:** a long procedure makes the reader rebuild the outline.

**Checked by:** `lint-ruff`.

**Not checked:** ruff counts statements only; whether a function stays at one
level of abstraction takes judgement.

### Keep cohesion high and coupling low, at every level

Each function, class, module and package owns one slice, grouped by what changes
together, behind a narrow interface.

**Why:** a typical change lands in one place instead of fanning out. See
[High cohesion, low coupling](../philosophy.md#high-cohesion-low-coupling--at-every-boundary).

**Checked by:** `lint-boundaries`.

**Not checked:** it takes judgement: what changes together, and where a boundary
belongs, is a reading of the code; the contracts catch only import cycles.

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

**Not checked:** it takes judgement: how risky a change is, and where to draw
the line, is a reading of the design.

### Enforce with a tool what a tool can check

A compiler, type checker, linter, import contract or test, rather than prose.

**Why:** a tool rejects the mistake when it is made; prose works only if read.

**Not checked:** it takes judgement: whether a tool could hold a rule is a
reading of the rule.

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

**Checked by:** `lint-python`.

**Not checked:** it takes judgement: when a mutation simplifies the logic is a
reading of the code; `python lint` checks only that data classes are frozen.

### Pass the clock, the environment and configuration in

Core logic never reads ambient state: the clock, environment variables,
configuration files, the platform, the current directory. Entry points read it
and pass the values in; tests pass their own.

**Why:** a function that reads ambient state behaves differently on each
machine and at each moment, and cannot be tested for a given one without
patching.

**Not checked:** it takes judgement: which code is the core and which the entry
point that may read ambient state is a reading of the code.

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

**Checked by:** `lint-boundaries`.

**Not checked:** it takes judgement: whether a field holds a sentence, or code
branches on text, is a reading of the code; the contracts see only imports.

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

**Not checked:** it takes judgement: which operations need a plan, and where
`dry_run` stops, is a reading of the code.

- **`dry_run` stops where the plan is made**, and never reaches the code that
  carries out a step. The CLI, the output modules and the handler know it, the
  loop that walks the plans included: it chooses between carrying out each step
  and running its preview, and labels the results as a dry run's.
- **A dry run returns the plan, or the result the plan predicts**: the same
  value a real run returns, built from the plan without carrying it out, so the
  edge renders both alike.
- **A plan a
  [batch marker](../cross-cutting-concerns/resilience.md#mark-a-batch-in-progress-and-offer-the-command-that-recovers-it)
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

**Checked by:** `lint-ruff`.

**Not checked:** ruff sees shell, SQL and HTML template strings only; Rich
markup, Markdown and CSV take a reading of where each string lands.

## Code Comments

### Comment why, never what

A comment holds what the code cannot say: why the obvious implementation lost,
an outside constraint (a tool's bug, a spec, a platform quirk), a trade-off and
its rejected alternative, an unchecked invariant, what retires a workaround.

**Why:** names and types already say what the code does, and a comment repeating
them drifts without failing anything. See
[Document the why, not the what](../philosophy.md#document-the-why-not-the-what).

**Checked by:** `lint-ruff`.

**Not checked:** it takes judgement: whether a comment explains why is a reading
of the code; ruff flags only commented-out code.

- Keep usage hints: how to run the code
  (`gh workflow run check-links.yml --ref <branch>` atop a workflow).
- When code seems to need a "what" comment, rename, extract a helper, name a
  constant or tighten a type instead, and delete the comment. That includes a
  banner repeating function names.
- Docstrings, Scaladoc and JSDoc are documentation, not comments: see
  [Document every public module, class and function](#document-every-public-module-class-and-function).
- Delete commented-out code. Update or remove a comment in the edit that changes
  its reasoning: a wrong comment is worse than none.

### Move a long explanation to the technical documents, and link to it

A comment or a doc comment gives the reason in a few lines. When explaining how
something works takes more than that, such as a mechanism several modules share,
a protocol, or why a design was chosen over the alternatives, write it in the
project's technical documents (`docs/internals.md`, `docs/architecture.md`, or
an ADR for a decision) and leave a one-line comment that links to the section:
`# Why the marker holds the plan: docs/internals.md › Recovering a batch`.

**Why:** a long comment is read only by whoever opens that file, and when the
same explanation is needed in several places, it gets copied and the copies
drift. A document is found from the index, read in one place, and kept up to
date by the change that changes the mechanism.

**Not checked:** it takes judgement: a check on a comment's length would also
flag the usage examples this rule allows.

- **Never repeat an explanation in several comments.** Explain it once in a
  document, and link to it from each place that needs it.
- **Keep in the comment what only that line needs**: the constraint that forces
  this line, the bug it works around, what retires it. Move the rest.
- **A script's opening comment may still say how to run it**, with an example,
  as [Comment why, never what](#comment-why-never-what) allows for usage hints.
- A long comment is left to the reviewer and the audit: a check on its length
  would also flag the usage examples this rule allows.

### Document every public module, class and function

Give each a doc comment in the language's own form (a Python docstring,
Scaladoc, JSDoc) saying what it does or holds, for a reader who sees only that:
the purpose, what a function returns, and what the signature does not say
(units, ownership, errors raised, side effects). Tests are exempt: a test's name
says what it checks.

**Why:** doc comments are what the editor shows on hover, what generated API
documentation and CLI help are made of, and what a caller reads instead of the
body. Unlike a comment inside the code, saying what is their job.

**Checked by:** `lint-ruff`.

**Not checked:** ruff checks that a docstring exists and its first line; whether
it says what the signature does not takes judgement.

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

**Not checked:** it takes judgement: whether a name is the domain's word is a
reading of the domain.

- **kebab-case on every surface a user types**: commands, sub-commands, long
  options, configuration keys, user-defined slugs, mise tasks, files in `docs/`.
- **A duration** uses the language's duration type, or ends with its unit
  (`timeout_seconds`).
- **Abbreviate only what the domain abbreviates**, listed in the project's
  `docs/domain.md` glossary (`ms` for media source, `src`/`dst`).
