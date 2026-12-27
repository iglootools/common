# Philosophy

The reasoning behind the iglootools guidelines: how work flows, how systems are
designed, how code and documentation are written, and how people and agents
share a codebase. A guideline says what to do and why in a sentence. This
document holds the reasoning that more than one guideline rests on.

<!-- toc -->
**On this page**

- [Applying this document](#applying-this-document)
- [Workflow](#workflow)
  - [Async by default](#async-by-default)
  - [Shorten every feedback loop](#shorten-every-feedback-loop)
  - [Automate the toil](#automate-the-toil)
  - [Do fewer things, do them completely](#do-fewer-things-do-them-completely)
  - [Small, reviewable changes](#small-reviewable-changes)
  - [No broken windows workflow](#no-broken-windows-workflow)
  - [Reproducible environments](#reproducible-environments)
- [Architecture and System Design](#architecture-and-system-design)
  - [Task-driven interfaces, not CRUD](#task-driven-interfaces-not-crud)
  - [High cohesion, low coupling — at every boundary](#high-cohesion-low-coupling--at-every-boundary)
  - [Event-driven, append-only, replayable](#event-driven-append-only-replayable)
  - [Errors as first-class values](#errors-as-first-class-values)
  - [Observability is not optional](#observability-is-not-optional)
  - [Security as a default, not a phase](#security-as-a-default-not-a-phase)
  - [Assume failure in distributed systems](#assume-failure-in-distributed-systems)
- [Coding](#coding)
  - [Correctness over convenience](#correctness-over-convenience)
  - [Explicit over implicit](#explicit-over-implicit)
  - [Functional style preferred](#functional-style-preferred)
  - [Rendering belongs to the external interfaces](#rendering-belongs-to-the-external-interfaces)
  - [Document the why, not the what](#document-the-why-not-the-what)
  - [Name things precisely](#name-things-precisely)
  - [Test behavior, not implementation](#test-behavior-not-implementation)
  - [Make the right thing easy and the wrong thing hard](#make-the-right-thing-easy-and-the-wrong-thing-hard)
  - [Design for deletion](#design-for-deletion)
  - [Make everything inspectable](#make-everything-inspectable)
- [Documentation](#documentation)
  - [Write for one reader with one intent](#write-for-one-reader-with-one-intent)
  - [State each fact once](#state-each-fact-once)
  - [A rule carries its reason](#a-rule-carries-its-reason)
- [People and AI agents](#people-and-ai-agents)
  - [Documentation for people first, agent configuration for the gaps](#documentation-for-people-first-agent-configuration-for-the-gaps)
  - [Invest in the harness, not in the instructions](#invest-in-the-harness-not-in-the-instructions)
  - [Practices that are good on their own and help agents](#practices-that-are-good-on-their-own-and-help-agents)
  - [What agents make affordable](#what-agents-make-affordable)
<!-- tocstop -->

## Applying this document

These principles are defaults. A project may reach a different conclusion about
layering, error handling or event sourcing, as long as it documents why and what
would retire the exception, as
[Documented Exceptions](applying-the-guidelines.md#documented-exceptions)
describes. Take that as seriously here as for a concrete rule: nothing fails
when a principle is quietly dropped.

## Workflow

### Async by default

**Do your homework before asking for someone's time.**

Before raising a discussion, write a design doc: define the problem, compare the
alternatives and recommend one. Then ask for feedback in writing. Others review
it on their own schedule, a record remains, and writing exposes the gaps that
talking glosses over.

Keep meetings and calls for ambiguous questions that a conversation settles
faster than another round of comments.

### Shorten every feedback loop

**The faster you see the effect of a change, the faster you can iterate.**

Waiting for feedback loses context, so treat a slow workflow as a bug.

- Separate fast tests (unit, in-memory) from slow ones (integration, filesystem,
  network), so the common case runs in seconds.
- Build demo commands that run the functionality end to end on fake data, with
  no manual setup.
- Generate sample output for formatting functions and visual components, so a
  change is reviewed at a glance.
- Provide commands that seed test environments.

### Automate the toil

Automate what you do by hand more than twice. Formatting, linting, type checking
and tests run automatically, in CI, in hooks or in the editor, so that code
review can focus on design and correctness. The same goes for environment setup,
data seeding and deployment: a manual step is eventually skipped or done wrong.

### Do fewer things, do them completely

**One finished feature is better than three half-done ones.** Half-done features
accumulate unhandled corner cases, break while something else is being built,
and erode trust in the system.

A feature that works but lacks tests, docs and error handling is unfinished. Fix
bugs before adding features. Do not chase quick wins that each end up 20% done:
reduce the scope until what you ship meets the full quality bar. This applies to
sprints, pull requests and commits alike.

**Define the quality bar and enforce it.** Keep checklists that cover
documentation, tests, testability (can the feature be tested in isolation?),
introspection (can someone inspect what happened?), manual testing, error
messages, dry-run support, logging, operations, security and configuration.
Without one, the first feature gets thorough tests and the fifth ships with
none.

### Small, reviewable changes

Reviewers skim a large, messy pull request and miss its problems. Keep one
concern per commit and one intent per pull request, and invest in the commit
history.

Different kinds of change need different reviews. A refactoring is checked for
the absence of change, and a behaviour change is read line by line. A commit
that mixes them forces the reviewer to read all of it line by line.

A branch records the change, not the effort that went into it. A fix-up added on
top makes the reviewer read code that a later commit removes. Until the branch
is merged, its history is a draft to revise. Once merged, it is append-only.

### No broken windows workflow

Treat a bug as an unfinished feature, not as work to triage later: a known bug
left open signals that low quality is acceptable. Fix small things as you meet
them: a misleading error message, a missing test, an outdated comment, a
confusing name, missing introspection tooling. Investigate strange behaviour
even when things seem to work, since it often hides a problem that surfaces
later in worse conditions. Technical debt is kept in check this way, not in
dedicated sprints.

### Reproducible environments

Pin dependencies, use lock files, and script the development setup. A build that
depends on implicit system state breaks for someone else. A new contributor
should be productive within minutes. CI runs in the same environment as local
development wherever possible, because bugs hide where the two differ.

Further reading on workflow and craft:

- [The Pragmatic Programmer](https://pragprog.com/titles/tpp20/the-pragmatic-programmer-20th-anniversary-edition/)
  by Hunt & Thomas: the original "broken windows" metaphor for software
- [Accelerate](https://itrevolution.com/product/accelerate/) by Forsgren, Humble
  & Kim: research backing short feedback loops, small batches and continuous
  delivery

## Architecture and System Design

### Task-driven interfaces, not CRUD

Design APIs, CLIs and UIs around the tasks users perform, not around the shape
of the data model. Each command or mutation represents one intent, with precise
inputs, outputs and errors, rather than accepting and returning a bag of
properties. An operation that can fail in three ways surfaces three errors, not
a generic 400.

Always build a CLI as the first client. It forces two things:

- A task-driven design: a usable CLI needs precise options and subcommands, not
  a JSON blob.
- An API client that exposes every error as a value.

If the CLI cannot express an operation cleanly, the API under it is too coarse.

### High cohesion, low coupling — at every boundary

Keep related things together, and let unrelated things communicate through
narrow, explicit interfaces. This applies to functions, modules, packages,
repositories and teams.

A monorepo that lumps everything together hides coupling rather than removing
it. Many repositories with tangled dependencies are no better: every feature
needs coordinated pull requests in five places.

Aim for 80% of changes to affect a single repository. Each unit owns one slice
of the domain, exposes a stable contract, and evolves on its own. When changes
routinely cross many boundaries, the boundaries are in the wrong place.

Group by domain first, technical responsibility second: `album/`, `gallery/`,
`sync/`, `snapshots/`, not `models/`, `services/`, `cli/`, `utils/`. A feature
changes its model, its logic and its command together, so a layer-first layout
spreads it across every top-level package, while a domain-first layout keeps it
in one. Technical layers belong inside a domain package (`album/cli/`,
`album/store/`) and in the contracts between packages. Shared code with no
domain of its own, such as a process runner or a formatting helper, gets a small
technical package, which the domain packages depend on and never the reverse.

A team, too, should own a slice of the system end to end, and need little
coordination with others for most changes.

### Event-driven, append-only, replayable

**Events as the source of truth.** Prefer event sourcing and append-only logs to
mutable state in a database. The sequence of events *is* the data, and the
current state is a view that can be rebuilt from it. That gives a complete audit
trail, lets you reproduce a bug by replaying, and allows new projections without
migrating existing state.

**Separate reads from writes.** Follow CQRS: the path that accepts commands and
produces events is distinct from the path that serves queries. Write models
optimize for consistency and validation, read models for the queries callers
need. Each side stays simple and scales on its own. The price is that the read
side lags behind, so
[tell callers when a write shows, and let them check](cross-cutting-concerns/resilience.md#state-when-a-write-becomes-visible-to-reads-and-let-the-caller-check-that-it-has).

**Append-only over in-place mutation.** Append new entries rather than updating
or deleting existing ones, as write-ahead logs, event logs and immutable files
do. A failed update then loses no data, replication is simpler, and the state at
any point in time can be recovered.

**Derive state, don't store it.** Materialized views, caches and aggregates can
be rebuilt from the event log. When a projection is stale or wrong, replay
instead of patching it. A schema change is then a new projection, backfilled
from history.

**Make processing idempotent.** Running an operation twice gives the result of
running it once, for event handlers, file imports, data migrations and API calls
alike. Retries and crash recovery are then safe, and nobody has to ask whether a
change was already applied.

**Preserve data, build tooling around it.** Never destroy information for
convenience. Keep the full source, and build views and summaries on top. Merge
rather than squash in git: a full history can be summarized later, while a
squash discards the steps for good.

**Design for replay and recovery.** A process that crashes midway restarts from
the last checkpoint and produces the correct result. This follows from an
append-only, idempotent design.

Further reading on event sourcing, stream processing and derived data:

- [Designing Data-Intensive Applications](https://dataintensive.net/) by Martin
  Kleppmann
- [Versioning in an Event Sourced System](https://leanpub.com/esversioning) by
  Greg Young, on event sourcing
- [CQRS Documents](https://cqrs.wordpress.com/wp-content/uploads/2010/11/cqrs_documents.pdf)
  by Greg Young, on CQRS, task-based interfaces and event sourcing
- [I Heart Logs](https://www.oreilly.com/library/view/i-heart-logs/9781491909379/)
  by Jay Kreps
- [The Log: What every software engineer should know about real-time data's unifying abstraction](https://web.archive.org/web/20260612105408/https://engineering.linkedin.com/distributed-systems/log-what-every-software-engineer-should-know-about-real-time-datas-unifying)
  by Jay Kreps (LinkedIn retired the original URL; this is the Wayback snapshot
  of it)
- [Domain-Driven Design](https://www.domainlanguage.com/ddd/) by Eric Evans
- [Implementing Domain-Driven Design](https://www.oreilly.com/library/view/implementing-domain-driven-design/9780133039900/)
  by Vaughn Vernon
- [Release It!](https://pragprog.com/titles/mnee2/release-it-second-edition/) by
  Michael Nygaard

### Errors as first-class values

An error is a specific, typed value carrying everything known about what went
wrong, whether it is returned or raised. Where the language has an idiom for it
(`Either` in Scala, `Result` in Rust), return the errors a caller is expected to
handle, so the signature says what can fail. Where the idiom is to raise
everything, as in Python, the errors stay just as specific, and the caller has
to handle them exhaustively. A bug, such as a broken invariant, is always
raised: it needs fixing, not handling.

An unhandled error halts the system. A crash makes you deal with the problem,
while a silent failure hides it until it corrupts state or breaks something
unrelated, too late to trace back to its cause.

### Observability is not optional

Design logging, metrics and tracing in from the start, not after the first
production incident. You cannot operate a system if you cannot tell from the
outside what it is doing. Structured logs, correlation IDs and health checks are
what the people running it work with, and they decide whether a failure at 3 AM
takes five minutes or several hours to diagnose.

### Security as a default, not a phase

Security is part of a feature being done, not a review step before launch.
Secrets stay out of code and version control. Access follows least privilege.
Inputs are validated at system boundaries. Dependencies are scanned and updated.
Left for later, security is applied unevenly: the critical paths get reviewed,
the internal tooling does not, and the breach comes from there.

### Assume failure in distributed systems

Networks partition, processes crash and clocks drift in normal operation. Design
for the failure first: a timeout on every external call, retries with
exponential backoff, circuit breakers against cascading failures. That the happy
path worked does not show the system is correct. Ask whether the rest of it
degrades gracefully when a component fails.

## Coding

### Correctness over convenience

The default is safe. Destructive operations require an explicit opt-in, and a
dry run is always available. Errors surface early with clear messages. When the
tool is unsure, it asks rather than guesses.

### Explicit over implicit

Functions receive what they need as parameters, timestamps, platform details and
configuration included, rather than reading global or ambient state. Their
behaviour is then predictable, and testable without mocks or patches.

### Functional style preferred

Prefer pure functions, immutable data and expressions to procedures, mutable
state and statements. Build a value in one expression, so its shape is visible
where it is defined: in Python, with frozen data classes, comprehensions and
unpacking. Keep effects apart from decisions: a decision transforms data, and
a separate step reads or writes it. Mutate only where it simplifies the logic.

### Rendering belongs to the external interfaces

Core logic produces data (results, errors, paths), and each external interface,
be it a command line, a web API or a web UI, decides what its caller reads. The
same result can then be printed to a terminal, returned as JSON, exported as CSV
or asserted on in a test, and rewording a message breaks no test.

The external interface is also where text changes language. A name or a path is
data until it is spliced into terminal markup, HTML, a shell command or a CSV
row. There it must be escaped for that language, or kept apart from it by the
API, as an argument list or a parameterized query does. Getting this wrong
rarely crashes: it silently drops or reinterprets characters, for the inputs
nobody tested. It is the same mistake as an injection, with corrupted output
instead of an exploit.

### Document the why, not the what

Code shows what happens; comments explain why. The names of functions, types and
variables carry the what, and a comment that repeats them goes out of date
without failing anything. When the code is not clear, fix the code with a better
name, an extracted helper or a named constant. Document the constraints,
trade-offs and non-obvious decisions that would otherwise be lost, in an
Architecture Decision Record (ADR) when a choice affects several components.
Someone reading the code six months later should learn why it does not take the
obvious alternative.

### Name things precisely

A good name makes the code explain itself, and a misleading one is worse than a
vague one, because it hides the truth. Rename when your understanding changes: a
rename costs almost nothing, while a misleading name costs every reader.
Struggling to name something often means the concept itself is unclear.

### Test behavior, not implementation

Assert on observable outcomes (return values, state changes, output), not on
which methods were called or in what order. A test tied to the implementation
breaks on every refactor, and verifies that the code does what it does, not what
it should.

### Make the right thing easy and the wrong thing hard

APIs, defaults and project structure lead users to correct usage, through safe
defaults, restrictive types and clear names. When misuse is common, fix the
interface rather than adding a warning to the documentation.

### Design for deletion

Write code that is easy to remove, in small, decoupled modules with clear
boundaries. If removing a feature touches dozens of files, the coupling is too
tight.

### Make everything inspectable

Prefer plain text formats (TOML, UTF-8 text, directories) when the data model
allows it: `ls`, `cat` and a text editor read them. Where a binary format or a
database is necessary, build the tooling that shows its contents, such as a dump
command, a readable export or structured logging. Anyone should be able to tell
what happened and why without reverse-engineering the storage format.

Further reading on coding philosophy:

- [A Philosophy of Software Design](https://web.stanford.edu/~ouster/cgi-bin/book.php)
  by John Ousterhout
- [Simple Made Easy](https://www.infoq.com/presentations/Simple-Made-Easy/) by
  Rich Hickey (talk)
- [The Value of Values](https://www.infoq.com/presentations/Value-Values/) by
  Rich Hickey (talk)
- [Out of the Tar Pit](http://curtclifton.net/papers/MosesSchonworkerTarPit.pdf)
  by Moseley & Marks (paper)

## Documentation

Documentation carries a decision or a convention to people who were not there
when it was made. It deserves the care code gets, because it fails silently, by
drifting from what is true.

### Write for one reader with one intent

A reader opens a document to do one thing: learn the project, get a task done,
look up a fact, understand why something works as it does, find out what a
change must respect, or recover what was decided. Each intent wants a different
shape: a tutorial walks one path, a reference is complete and austere, an
explanation argues. A document that serves two serves both badly: the person
looking up an option wades through a story, and the person learning gets a
table. So each document has one kind, opens by saying who it is for, and is
split when it grows a second intent. The kinds, in
[documentation/writing.md](documentation/writing.md), are those of
[Diátaxis](https://diataxis.fr/) plus rules, records and indexes.

### State each fact once

A fact written in two places will one day be true in only one of them, and
nothing fails when that happens. The reader cannot tell which copy is current,
and whoever edits one does not know about the other. Give every fact one home,
the document whose reader needs it most, and link to it from everywhere else. A
link costs the reader one click; a copy costs every future edit. An index says
where something is and when to read it, never what it says. Generating
documentation from the code is the strongest form of this: the code is the home,
and a check holds the document to it.

### A rule carries its reason

With its reason, a reader can tell when a rule applies, when it does not, and
how firmly to hold it. A rule that prevents a silent failure, such as a release
that ships as `0.0.0`, is held rigidly. One that serves consistency or taste
gives way to a documented reason. The reason also says when the rule can be
retired. So every guideline gives its why in a sentence next to the rule. A
longer argument goes to the end of the guideline, and one that several
guidelines share goes in this document.

## People and AI agents

**No practice should exist only because an AI agent does the work.** An agent is
a contributor that lacks the context a team member builds up over months, reads
only what is written down, and works fast enough to take a wrong turn many times
before anyone looks. What helps it also helps a new team member or a reviewer:
written conventions, fast and unambiguous feedback, and a design that contains
mistakes. Choose practices that pay for themselves with human contributors
alone. A practice that only an agent needs points to a gap in the human setup:
fix that gap.

### Documentation for people first, agent configuration for the gaps

Write what a person needs (architecture, conventions, how to build and test, why
things are the way they are) in the project's docs, not in `AGENTS.md`. A rule
that exists only in agent configuration is invisible to the people who review
the agent's work: nobody notices when it goes stale, and the human contributors
never get it.

`AGENTS.md`, skills, plugins, hooks and commands then deliver that
documentation: they point at the right document at the right moment, load a
layer's conventions when its files are edited, and wrap a multi-step workflow
into a command. They also hold the few things only an agent needs, but never the
only copy of a rule. This repository works that way: the guidelines are written
for people, and the plugin's skills and hooks decide when an agent reads them.

**Let the people who own an area set its conventions.** Whoever knows an area
best (storage, the CLI, the event schema, the CI pipeline) writes its
conventions and frameworks, and keeps them next to the code they govern.
Everyone else, person or agent, follows them when a change touches that area.
That scales better than review comments repeated on every pull request.

### Invest in the harness, not in the instructions

Improve the environment a change is made in, rather than telling each
contributor how to make it. A framework that makes the right structure the easy
one, a convention loaded where it applies, a policy enforced by a check, a task
that answers in seconds: each is built once and then corrects every contributor
on every change. An instruction (a review comment, a paragraph in a guide, a
line in a prompt) has to be read, remembered and applied each time, and fails
silently when it is not. So for every mistake caught by hand, ask what would
have caught it automatically. Instructions are for what is left.

### Practices that are good on their own and help agents

These practices serve anyone who has to make a change without knowing
everything, agents included. They are what the harness is made of:

- **Tight feedback loops**
  ([Shorten every feedback loop](#shorten-every-feedback-loop)). An agent
  iterates by trying something and reading the result. A test suite that runs in
  seconds lets it check every step instead of guessing.
- **Machine-checked rules over written ones**
  ([Automate the toil](#automate-the-toil),
  [Make the right thing easy and the wrong thing hard](#make-the-right-thing-easy-and-the-wrong-thing-hard)).
  A tool rejects a mistake with a precise message when it is made; prose is for
  the rules no tool can check. The checks reach from the language to the
  repository:
  - *Types*: a statically typed language, or a type checker such as ty over
    fully annotated code, with types that make illegal states unrepresentable:
    an enum rather than a string, a frozen dataclass rather than a dict, a
    distinct type for a validated value.
  - *Data at the boundary*: a schema, such as a pydantic model, that rejects a
    malformed config or input when it is read rather than when it is used.
  - *Linters and formatters*: ruff, shellcheck, rumdl and dprint, including
    rules that ban an API outright, as ruff's banned-API rule forbids patching
    in tests.
  - *Architecture*: import contracts that hold module boundaries, and a check
    that fails on dead code.
  - *Derived files*: a lint that fails when a generated reference, a table of
    contents or a lock file no longer matches its source.
  - *The repository*: rulesets that refuse a force-push or deletion of the
    default branch, a change that skips a pull request, a merge before CI
    passes, and a release tag rewritten after the fact; a validator for the
    Renovate config; a link checker.
- **Structured errors and inspectable state**
  ([Errors as first-class values](#errors-as-first-class-values),
  [Make everything inspectable](#make-everything-inspectable)). An agent
  debugging a failure has only what the system shows it. An error kind with its
  fields and a dump command do more for it than a stack trace and a binary file.
- **Architecture that grades risk.** Separating reads from writes
  ([Event-driven, append-only, replayable](#event-driven-append-only-replayable))
  also separates how much a change can break. A change to a read model can at
  worst produce a wrong view, which a replay rebuilds; a change to the write
  path decides which events are recorded permanently. Review effort follows the
  risk: lighter on the read side, heaviest on commands, event schemas and
  anything destructive. In the same way, a change confined to one module behind
  a narrow interface
  ([High cohesion, low coupling](#high-cohesion-low-coupling--at-every-boundary))
  is cheaper to review than one that crosses five.
- **Small, reviewable changes**
  ([Small, reviewable changes](#small-reviewable-changes)). Agents produce code
  faster than people can review it. One intent per change keeps the review
  meaningful.

### What agents make affordable

Agents lower the cost of work that was always worth doing but too tedious or
broad to get done. Its output is still something people use and review, never
knowledge only an agent holds:

- **Building the harness.** A custom lint rule, a generator with its `--check`
  or a script that verifies a lock file used to cost more than the mistakes it
  would catch. Now more rules can move from prose to a check
  ([Invest in the harness](#invest-in-the-harness-not-in-the-instructions)).
- **Auditing against the guidelines.** Reading a whole codebase against every
  rule finds where the code drifted, and where a guideline is unclear,
  duplicated or wrong.
- **Keeping documentation true.** Finding every copy of a fact, every stale
  link, and every document that no longer matches the code.
- **Carrying a change across repositories.** Adopting a renamed task, a new
  check or a moved file in every project, one reviewable pull request each,
  before the projects drift apart.
- **Checking before trusting.** Reading a dependency's source, the diff between
  two releases, or the documentation a decision rests on.
