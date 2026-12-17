# Philosophy

The reasoning behind every iglootools guideline and practice: how work flows,
how systems are designed, how code and documentation are written, and how people
and agents share a codebase. The guidelines say what to do, compactly, and why
in a sentence, with a longer reason in the file's own Rationale section. This
document holds the reasoning that more than one guideline rests on, argues it at
length, and grows as the reasoning does.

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
  - [Presentation at the edges](#presentation-at-the-edges)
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

These are defaults, not dogma. Where an exception goes and the bar its rationale
has to meet are in
[applying-the-guidelines.md › Documented Exceptions](applying-the-guidelines.md#documented-exceptions).

That standard covers the reasoning below as much as the concrete rules it
underpins, and it is easier to neglect here: nothing fails when a principle is
quietly dropped, whereas a rule at least has a file to be missing from. A
project may reach a different conclusion about layering, error handling or event
sourcing than the one argued here — document what led to it, and name what would
retire it.

## Workflow

### Async by default

**Do your homework before requesting someone's time.**

Synchronous communication — meetings, calls, shoulder taps — should be the
exception, not the default. Before raising a discussion, prepare a design doc:
define the problem, evaluate alternatives, and present a recommendation. Then
request async feedback. This respects everyone's focus time, produces a written
record that others can review on their own schedule, and forces clearer thinking
— writing exposes gaps that talking glosses over.

Reserve synchronous discussions for genuinely ambiguous situations where
real-time back-and-forth will resolve things faster than another round of
written comments.

### Shorten every feedback loop

**The faster you can see the effect of a change, the faster you can iterate.**

Every minute spent waiting for feedback is a minute of lost context. If a
workflow feels slow, treat that as a bug worth fixing.

- Invest in making feedback instant wherever possible.
- Separate fast tests (unit, in-memory) from slow ones (integration, filesystem,
  network) so the **common case runs in seconds**.
- Build demo commands that exercise the functionality end-to-end with fake data
  — no manual setup required.
- For formatting functions and visual components, generate sample output with
  representative data so changes can be reviewed at a glance.
- Provide tooling that seeds test environments instantly rather than requiring
  manual setup steps.

### Automate the toil

If you do something manually more than twice, automate it. Formatting, linting,
type checking, and test execution should run automatically — in CI, in
pre-commit hooks, or in editor integrations. Humans should not have to remember
to run the formatter or check for lint errors; the system should enforce
standards so that code review can focus on design and correctness, not style.
The same applies to environment setup, data seeding, and deployment: every
manual step is a step that will eventually be skipped or done wrong.

### Do fewer things, do them completely

**Shipping one fully finished feature is better than shipping three half-done
ones.** Half-done features accumulate unhandled corner cases that are hard to
reason about, cause things to break while building something else, and erode
trust in the system.

A feature that works but lacks tests, docs, and error handling is unfinished —
it just has the illusion of progress. Fix bugs before implementing new features.
Resist the temptation to chase "low-hanging fruit" — a backlog full of quick
wins that are each 20% done is worse than a short list of things done properly.
Reduce scope aggressively so that what you do ship meets the full bar of
quality. This applies to sprints, pull requests, and individual commits: each
unit of work should be complete, not just functional.

**Define the quality bar and enforce it.** Define standards and maintain
implementation checklists that cover the full scale of concerns: documentation,
tests, testability (can the feature be tested in isolation?), introspection
tooling (can someone inspect what happened?), manual testing workflows, error
messages, dry-run support, logging, operations, security, and configuration.
Without a checklist, these concerns get addressed unevenly — the first feature
gets thorough tests, the fifth one ships with none. The checklist makes
thoroughness a habit rather than a heroic effort.

### Small, reviewable changes

Large, messy PRs don't get reviewed well — reviewers skim, miss problems, and
rubber-stamp. Keep changes focused: one concern per commit, one intent per PR.
Invest in the Git commit history. This pairs naturally with "do fewer things
completely" — small scope, fully finished.

Different kinds of change call for different kinds of review. A refactoring is
checked for the absence of change, and a behaviour change is read line by line,
so a commit that mixes them forces the reviewer to read every line of both with
full attention. In the same way, a branch records the change, not the effort
that went into it. A fix-up added on top of the branch makes the reviewer read
code that a later commit removes, so until the branch is merged its history is a
draft to be revised. Once merged, it is append-only like everything else.

### No broken windows workflow

Treat bugs as unfinished features, not as a separate category of work to be
triaged later. A known bug that stays open signals that low quality is
acceptable — and that signal compounds. Fix small things as you encounter them:
a misleading error message, a missing test, an outdated comment, a confusing
name, missing tooling for introspection. Leave every file you touch in a better
state than you found it. Investigate any strange behavior, even if things seem
to "work" — oddities often hide real problems that surface later in worse
conditions. Technical debt is not paid down in dedicated sprints; it is kept in
check by refusing to walk past problems.

### Reproducible environments

Pin dependencies, use lock files, and script the development setup. "Works on my
machine" is a symptom of environment drift. If the build depends on implicit
system state, it will break for someone else. A new contributor should be
productive within minutes, not days. CI should run in the same environment as
local development whenever possible - when environments diverge, bugs hide in
the gap.

Further reading on workflow and craft:

- [The Pragmatic Programmer](https://pragprog.com/titles/tpp20/the-pragmatic-programmer-20th-anniversary-edition/)
  by Hunt & Thomas — the original "broken windows" metaphor for software
- [Accelerate](https://itrevolution.com/product/accelerate/) by Forsgren, Humble
  & Kim — research backing short feedback loops, small batches, and continuous
  delivery

## Architecture and System Design

### Task-driven interfaces, not CRUD

Design APIs, CLIs, and UIs around the tasks users actually perform — not around
the shape of the data model. No CRUD-style endpoints that accept and return a
bag of properties as a meaningless chunk. Each command or mutation should
represent a specific intent with precise inputs, precise outputs, and precise
error handling. If an operation can fail in three distinct ways, the interface
should surface three distinct errors — not a generic 400.

Always implement a CLI as the first client. This is a forcing function for two
things:

- Task-driven design (User-friendly CLIs don't tolerate passing big JSON blobs —
  you need precise flags and subcommands)
- Maintaining an API client that exposes all errors explicitly as values.
If the CLI can't express an operation cleanly, the underlying API is too coarse.

### High cohesion, low coupling — at every boundary

Draw boundaries so that related things live together and unrelated things
communicate through narrow, explicit interfaces. This applies to functions,
modules, packages, repositories, and teams alike.

A monorepo that lumps everything together does not solve coupling — it hides it.
Conversely, splitting into many repos with tangled dependencies just distributes
the monolith across git remotes, requiring coordinated PRs in five places for
every feature.

The goal is that 80% of changes affect a single repository — not because
everything is in one place, but because dependencies are handled mindfully. Each
unit should own a coherent slice of the domain, expose a stable contract, and
evolve independently. When a change routinely fans out across many boundaries,
the boundaries are in the wrong place.

Group by domain first, technical responsibility second. The primary split of a
codebase follows its domain and subdomains — `album/`, `gallery/`, `sync/`,
`snapshots/` — not its technical layers — `models/`, `services/`, `cli/`,
`utils/`. A feature changes its model, its logic and its command together, so a
layer-first layout spreads every feature across every top-level package, while a
domain-first layout keeps it in one. Technical layering still matters, but it
belongs *inside* a domain package (`album/cli/`, `album/store/`) and in the
contracts between packages, not as the top-level shape of the tree. Code that is
genuinely shared and has no domain of its own — a process runner, a formatting
helper — earns a small technical package, and it is a dependency of the domain
packages, never the other way around.

The same logic applies to team structure: a team should own a coherent slice of
the system end-to-end, with minimal cross-team coordination needed for most
changes. If every feature requires syncing across multiple teams and technical
boundaries, the ownership boundaries are in the wrong place.

### Event-driven, append-only, replayable

**Events as the source of truth.** Prefer event sourcing and append-only logs
over mutable state in a database. The sequence of events *is* the data — current
state is a derived view that can be rebuilt at any time. This gives you a
complete audit trail, makes debugging straightforward (replay to reproduce), and
keeps the door open for new projections without migrating existing state.

**Separate reads from writes.** Follow CQRS: the path that accepts commands and
produces events should be distinct from the path that serves queries. Write
models optimize for consistency and validation; read models optimize for the
queries callers actually need. This separation keeps each side simple and
independently scalable, and avoids the compromises of a single model that tries
to serve both.

**Append-only over in-place mutation.** Treat storage as a log. Append new
entries rather than updating or deleting existing ones. Write-ahead logs (WALs),
event logs, and immutable file structures all follow this pattern. Append-only
storage is inherently safer (no data loss from a failed update), simpler to
replicate, and naturally supports point-in-time recovery.

**Derive state, don't store it.** Materialized views, caches, and aggregates
should be rebuildable from the event log. If a projection becomes stale or
wrong, the fix is to replay — not to patch the derived data. This keeps the
event log authoritative and reduces the cost of schema changes: add a new
projection, backfill from history, done.

**Make processing idempotent.** Running the same operation twice should produce
the same result as running it once. This applies at every level — event
handlers, file imports, data migrations, API calls. Idempotency makes retry
safe, crash recovery straightforward, and eliminates an entire class of "was
this already applied?" bugs.

**Preserve data, build tooling around it.** Never destroy information for
convenience. Keep the full-fidelity source and build views, summaries, or
simplified formats on top. Use merges instead of squashes in git — the full
commit history is preserved and can always be summarized later, but a squash
permanently discards the individual steps. The same principle applies
everywhere: keep originals, derive what you need, and invest in tooling that
makes the rich data easy to work with rather than throwing it away to make the
simple case simpler.

**Design for replay and recovery.** If a process crashes mid-way, restarting
from the last checkpoint should produce the correct result. This is a natural
consequence of append-only, event-driven, idempotent design — lean into it
rather than bolting it on.

For a deeper treatment of these ideas — stream processing, derived data, and
logs as the fundamental abstraction:

- [Designing Data-Intensive Applications](https://dataintensive.net/) by Martin
  Kleppmann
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

Treat errors as data, not as control flow: a specific, typed value carrying
everything known about what went wrong, whether it is returned or raised. Where
the language has an idiom for it (`Either` in Scala, `Result` in Rust), return
the errors a caller is expected to handle rather than throwing exceptions that
propagate invisibly through the call stack. When errors are values, the type
system and function signatures make it clear what can fail — nothing is hidden.
A bug, a broken invariant, is different: it is raised, because it needs fixing,
not handling. Where the language's idiom is to raise everything, as in Python,
the errors stay just as specific, and handling them exhaustively is the
caller's job.

Unhandled errors should halt the system, not silently continue. A crash is a
forcing function: it makes you deal with the problem explicitly instead of
letting it compound unnoticed until it corrupts state or breaks something
unrelated. Silent failures are the most expensive kind — they hide problems
behind a facade of "working" until the damage is too deep to trace back to the
cause.

### Observability is not optional

Logging, metrics, and tracing should be designed in from the start, not bolted
on after the first production incident. If you can't tell what the system is
doing from the outside, you can't operate it. Structured logs, correlation IDs,
and health checks are not nice-to-haves — they are the interface between the
system and the people responsible for keeping it running. When something goes
wrong at 3 AM, observability is the difference between a five-minute diagnosis
and a multi-hour guessing game.

### Security as a default, not a phase

Security is not a separate review step or a pre-launch checklist — it is a
property of how things are built. Secrets stay out of code and version control.
Access follows least privilege. Inputs are validated at system boundaries.
Dependencies are scanned and updated. These are not extra work on top of the
feature; they are part of the feature being done. Treating security as an
afterthought guarantees that it will be addressed unevenly — the critical paths
get reviewed, the internal tooling doesn't, and that's where the breach comes
from.

### Assume failure in distributed systems

Networks partition, processes crash, clocks drift. These are not edge cases —
they are the normal operating mode. Design for the failure case first: timeouts
on every external call, retries with exponential backoff, circuit breakers to
avoid cascading failures. Treat "the happy path worked" as insufficient evidence
that the system is correct. The question is not *if* a component will fail, but
*when* — and whether the rest of the system degrades gracefully or falls over
with it.

## Coding

### Correctness over convenience

The default should be safe. Destructive operations require explicit opt-in.
Dry-run is always available. Errors are surfaced early with clear messages,
never swallowed. If the tool is unsure, it asks rather than guesses.

### Explicit over implicit

Functions receive what they need as parameters rather than reaching for global
or ambient state. Timestamps, platform details, and configuration are passed in,
not discovered internally. This makes behavior predictable and testable without
mocks or patches.

### Functional style preferred

Prefer pure functions, immutable data, and expressions over procedures, mutable
state, and statements. Build values in a single expression rather than
accumulating into mutable containers. For instance, in Python, frozen data
classes, comprehensions, and unpacking produce code where the shape of the
result is visible at the definition site. Side effects should be pushed to the
edges — core logic transforms data, the outer layer performs I/O. Mutation is
reserved for cases where it genuinely simplifies the logic.

### Presentation at the edges

Core logic produces data — results, errors as values, paths — and the edge of
the program decides how that data looks to a human. Keeping rendering out of the
core is what lets the same result be printed to a terminal, exported as CSV, or
asserted on in a test, and it is what keeps tests from breaking every time a
message is reworded. It is the presentation half of "side effects at the edges":
formatting is a concern of the output, not of the computation.

The edge is also where text changes language. A name or a path is data; the
moment it is spliced into terminal markup, HTML, a shell command or a CSV row it
becomes part of a language with its own syntax, and must be escaped for that
language — or kept apart from it by the API, as an argument list or a
parameterized query does. Getting this wrong rarely crashes. It silently drops
or reinterprets characters, for the inputs nobody tested with, which makes it
the quiet cousin of injection: the same mistake, with corrupted output instead
of an exploit.

### Document the why, not the what

Code shows what happens; comments should explain why. Don't restate what the
code already says: the names of functions, types and variables are what carry
the what, and a comment that repeats them is noise that drifts out of date
without failing anything. If the what is not clear from the code, fix the code —
a better name, an extracted helper, a named constant — rather than annotating
it. Document the constraints, trade-offs, and non-obvious decisions that would
otherwise be lost. For architectural choices that affect multiple components,
use Architecture Decision Records (ADRs) or equivalent. The goal is that someone
reading the code six months later can understand not just what it does, but why
it does it that way instead of the obvious alternative.

### Name things precisely

Names are the primary documentation. A well-chosen name makes the code
self-explanatory; a misleading name is worse than a bad one because it actively
hides the truth. Rename aggressively when understanding evolves — the cost of a
rename is near zero, the cost of a misleading name compounds every time someone
reads the code. If you struggle to name something, that is often a signal that
the concept itself is unclear and needs to be rethought.

### Test behavior, not implementation

Tests should assert on observable outcomes — return values, state changes,
output — not on internal mechanics like which methods were called or in what
order. Implementation-coupled tests break on every refactor and provide false
confidence: they verify that the code does what it does, not that it does what
it should. When tests assert on behavior, refactoring becomes safe and tests
remain meaningful.

### Make the right thing easy and the wrong thing hard

API design, defaults, and project structure should guide users toward correct
usage. If misuse is common, the design is wrong — fix the interface, don't add
documentation warnings. Safe defaults, restrictive types, and clear naming all
reduce the surface area for mistakes. The goal is that doing the right thing
requires less effort than doing the wrong thing.

### Design for deletion

Write code that is easy to remove, not just easy to extend. Small, decoupled
modules with clear boundaries can be ripped out when requirements change. If
removing a feature requires touching dozens of files, the coupling is too tight.
The measure of good architecture is not how easy it is to add code, but how easy
it is to remove it.

### Make everything inspectable

Prefer plain text formats (TOML, UTF-8 text, directories) when the data model
allows it — they are readable with `ls`, `cat`, and a text editor, with no
special tooling required. When binary formats or databases are necessary, invest
in tooling that makes their contents easy to inspect and debug — dump commands,
human-readable export, structured logging. The goal is that no part of the
system should be a black box: anyone should be able to understand what happened
and why without reverse-engineering the storage format.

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

Documentation is how a decision outlives the conversation it was made in, and
how a convention reaches someone who was not there. It deserves the care code
gets, because it fails the same way: silently, by drifting from what is true.

### Write for one reader with one intent

A reader opens a document to do one thing: learn the project, get a task done,
look up an exact fact, understand why something works the way it does, find out
what a change must respect, or recover what was decided. Each intent wants a
different shape. A tutorial walks one path, a reference is complete and austere,
an explanation argues. A document that serves two intents serves both badly: the
person looking up an option wades through a story, and the person learning gets
a table. So each document has one kind and opens by saying who it is for, and a
document that grows a second intent is split, with the halves linked. The kinds
are in [documentation/writing.md](documentation/writing.md). They follow
[Diátaxis](https://diataxis.fr/), plus what a codebase adds to it: rules,
records and indexes.

### State each fact once

A fact written in two places will one day be true in only one of them, and
nothing fails when that happens: the reader cannot tell which copy is current,
and whoever edits one copy does not know the other exists. Give every fact one
home, the document whose reader needs it most, and link to it from everywhere
else. An index says where something is and when to read it, never
what it says.
A link costs the reader one click; a copy costs every future edit, made twice or
not at all. Generating documentation from the code is the strongest form of
this: the code is the home, and a check holds the document to it.

### A rule carries its reason

A rule without a reason can only be obeyed or broken. With its reason, a reader
can tell when it applies, when it does not, and how firmly to hold it. A rule
whose reason is a silent mechanical failure, such as a release that ships as
`0.0.0`, is held rigidly. A rule whose reason is consistency or taste gives way
to a documented reason. The reason is also what lets a rule be retired once the
condition behind it is gone. So every guideline says why, in a sentence next to
the rule. A longer argument goes to the end of the guideline, and one that
several guidelines share lives in this document, where it can be developed
without burying the rules.

## People and AI agents

**No practice should exist only because an AI agent does the work.** An agent
working on the codebase is a contributor that lacks the context a team member
builds up over months, reads only what is written down, and works fast enough to
take a wrong turn many times before anyone looks. What helps it is what helps a
new team member or a reviewer: written conventions, fast and unambiguous
feedback, and a design in which a mistake stays contained. Choose practices that
pay for themselves with human contributors alone; that they also make agents
effective is a consequence, not the reason. A practice justified only by the
agent is a sign of a gap in the human setup, and that gap is the thing to fix.

### Documentation for people first, agent configuration for the gaps

Write the documentation a person needs — architecture, conventions, how to build
and test, why things are the way they are — in the project's docs, where people
read it. Do not start with `AGENTS.md`. A rule that exists only
in agent configuration is invisible to the people who review the agent's work,
so nobody notices when it goes stale, and the human contributors never get it at
all.

Agent-specific files then fill the gaps that human documentation cannot:
pointing at the right document at the right moment, loading the conventions of a
layer when its files are edited, and wrapping a multi-step workflow into a
command. `AGENTS.md`, skills, plugins, hooks, triggers and commands are delivery
mechanisms for knowledge that already exists in the docs, plus the few things
only an agent needs — never the only copy of a rule. This repository works that
way: the guidelines are written for people, and the plugin's skills and hooks
only decide when an agent reads them.

**Let the people who own an area set its conventions.** Whoever knows a layer
best — storage, the CLI, the event schema, the CI pipeline — writes the
conventions, guidelines and frameworks for it, and keeps them next to the code
they govern. Everyone else, people and agents alike, follows them when a change
touches that area, without having to rediscover them. A convention written once
by a specialist and loaded when it applies scales better than review comments
that repeat it on every pull request.

### Invest in the harness, not in the instructions

The leverage is in the environment a change is made in, not in telling each
contributor how to make it. Frameworks that make the right structure the easy
one, conventions written by the people who own an area, policies enforced by
automated checks, and tasks that answer in seconds: each is built once and then
corrects every contributor, person or agent, on every change. An instruction,
whether a review comment, a paragraph in a guide or a line in a prompt, has to
be read, remembered and applied each time, and fails silently when it is not.
So every mistake caught by hand, in review or after an agent's wrong turn, is a
prompt to ask what would have caught it automatically: a check, a type, a
framework, a convention loaded where it applies. Instructions are for what is
left.

### Practices that are good on their own and help agents

The workflow and architecture in this document already serve agents, because
they serve anyone who has to make a change without knowing everything. They are
what the harness is made of:

- **Tight feedback loops**
  ([Shorten every feedback loop](#shorten-every-feedback-loop)). An agent
  iterates by trying something and reading the result, so the time to a
  trustworthy result limits how fast it can work, just as it does for a person.
  A test suite that runs in seconds lets it check every step instead of
  guessing.
- **Machine-checked rules over written ones**
  ([Automate the toil](#automate-the-toil),
  [Make the right thing easy and the wrong thing hard](#make-the-right-thing-easy-and-the-wrong-thing-hard)).
  Compilers, type checkers, linters and enforced module boundaries reject a
  mistake with a precise message at the moment it is made. A rule that a tool
  can check should be checked by the tool; prose is for the rules that cannot
  be. The checks reach from the language to the repository:
  - *Types*: a statically typed language, or a type checker such as pyright
    over fully annotated code, with types that make illegal states
    unrepresentable: an enum rather than a string, a frozen dataclass rather
    than a dict, a distinct type for a value that has been validated.
  - *Data at the boundary*: a schema, such as a pydantic model, that rejects a
    malformed config or input when it is read rather than when it is used.
  - *Linters and formatters*: ruff, shellcheck, rumdl and dprint, including
    rules that ban an API outright, as ruff's banned-API rule forbids patching
    in tests.
  - *Architecture*: import contracts that hold module boundaries, and a check
    that fails on dead code.
  - *Derived files*: a lint that fails when a generated reference, a table of
    contents or a lock file no longer matches its source.
  - *The repository*: branch and tag protection, as rulesets that refuse a
    force-push or deletion of the default branch, any change that skips a pull
    request, a merge before CI passes, and a release tag rewritten after the
    fact; a validator for the Renovate config; a link checker.
- **Structured errors and inspectable state**
  ([Errors as first-class values](#errors-as-first-class-values),
  [Make everything inspectable](#make-everything-inspectable)). An agent
  debugging a failure has only what the system shows it, so an error kind with
  its fields and a dump command do more for it than a stack trace and a binary
  file.
- **Architecture that grades risk.** Separating reads from writes
  ([Event-driven, append-only, replayable](#event-driven-append-only-replayable))
  also separates how much a change can break. A change to a read model can at
  worst produce a wrong view, which is rebuilt by replaying the log; a change to
  the write path decides which events are recorded permanently. Review effort
  can then follow the risk: lighter scrutiny on the read side, the most on
  commands, event schemas and anything destructive. Clear boundaries do the same
  at a smaller scale: a change confined to one module behind a narrow interface
  ([High cohesion, low coupling](#high-cohesion-low-coupling--at-every-boundary))
  is cheaper to review than one that crosses five.
- **Small, reviewable changes**
  ([Small, reviewable changes](#small-reviewable-changes)). Agents produce code
  faster than people can review it, so a reviewer's attention runs out first.
  One intent per change is what keeps the review meaningful.

### What agents make affordable

Agents also lower the cost of work that was always worth doing and rarely got
done, because it was tedious or broad. The output still lands as something
people use and review, never as knowledge only an agent holds:

- **Building the harness.** A custom lint rule, a generator with its `--check`,
  a script that verifies a lock file in a scratch copy: each used to cost more
  than the mistakes it would catch. Cheaper to write, more of them clear the
  bar, and more rules move from prose to a check
  ([Invest in the harness](#invest-in-the-harness-not-in-the-instructions)).
- **Auditing against the guidelines.** Reading a whole codebase against every
  rule is a job nobody schedules. An audit that does it on request finds where
  the code drifted, and also where a guideline is unclear, duplicated or wrong,
  so both the system and the rules improve from the same pass.
- **Keeping documentation true.** Finding every copy of a fact, every stale
  link, every document that no longer matches the code, across files no single
  person holds in their head.
- **Carrying a change across repositories.** Adopting a renamed task, a new
  check or a moved file in every project, one reviewable pull request each,
  instead of letting projects drift apart until someone has the time.
- **Checking before trusting.** Reading a dependency's source, the diff between
  two releases, or the documentation a decision rests on, where a person would
  have taken it on faith.
