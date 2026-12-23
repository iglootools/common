# Domain, Architecture and Internals

What a project's three explanations of its code hold, how each is laid out, and
where the line between them falls: `docs/domain.md`, `docs/architecture.md` and
`docs/internals.md`. Read it before writing one of them, adding a section to
one, or moving content between them. When each is written, and under what name,
is in
[layout.md](../layout.md#write-the-documents-the-projects-shape-calls-for-one-name-per-role);
what every explanation shares is in
[writing.md › Explanation](../writing.md#answer-one-question-with-the-reasoning-beside-it).

<!-- toc -->
**On this page**

- [Between the three](#between-the-three)
  - [Put each fact in the document that answers its question](#put-each-fact-in-the-document-that-answers-its-question)
  - [Link the other two from the opening](#link-the-other-two-from-the-opening)
- [`domain.md`](#domainmd)
  - [Open with the problem, then the model at a glance](#open-with-the-problem-then-the-model-at-a-glance)
  - [Define each concept, then its relations, then its invariants](#define-each-concept-then-its-relations-then-its-invariants)
  - [Name what a user sees, never what only the code sees](#name-what-a-user-sees-never-what-only-the-code-sees)
  - [End with a glossary every other document draws on](#end-with-a-glossary-every-other-document-draws-on)
- [`architecture.md`](#architecturemd)
  - [Open with the stack, then the module overview](#open-with-the-stack-then-the-module-overview)
  - [State each layering rule with its reason, and leave the list to the check](#state-each-layering-rule-with-its-reason-and-leave-the-list-to-the-check)
  - [Say where each kind of new code goes](#say-where-each-kind-of-new-code-goes)
- [`internals.md`](#internalsmd)
  - [Group it by what a change to the behavior touches](#group-it-by-what-a-change-to-the-behavior-touches)
  - [Put each decision under the behavior it explains, as `Why …`](#put-each-decision-under-the-behavior-it-explains-as-why-)
  - [List every external command with its exact arguments](#list-every-external-command-with-its-exact-arguments)
<!-- tocstop -->

## Between the three

### Put each fact in the document that answers its question

| Document | Answers | Would stay true if |
|---|---|---|
| `domain.md` | *what* the project models: the concepts, how they relate, the rules between them | the code were rewritten from scratch, in another language |
| `architecture.md` | *how the code is structured*: its components and modules, how they relate and what may depend on what, where a new piece goes | the behavior changed, but the components and how they relate did not |
| `internals.md` | *how* the domain is carried out, and *why* that way: what is written where, in what order, what runs, what happens on failure | the code were reorganized, but behaved the same |

**Why:** a contributor goes to one document with one question. A fact filed
under the wrong one is not found by the reader who needs it, and is soon
restated in the right one, where the two copies drift.

**Not checked:** it takes judgement: which question a fact answers is a reading
of it.

The cases the projects have hesitated over:

- **A rule and how it is enforced** split: "a collection's members fall within
  its date" is domain; the check that verifies it, and when it runs, is
  internals.
- **A concept and its storage** split: what an album is, is domain; the
  directories and YAML files it is stored as are internals.
- **The tools the code is built on, and the tools it runs**: the language,
  frameworks and libraries that shape where code goes (Nuxt, Typer, Fabric)
  are architecture. The programs it runs at runtime (`rsync`, `exiftool`,
  `udisksctl`) and why each was chosen are internals. A list of building blocks
  in `architecture.md` names each one and links to its internals section.
- **A decision** goes beside the behavior it explains, in whichever document
  holds that behavior. One that spans components goes in the
  [architecture decision record](architecture-decision-record.md).
- **How the project was bootstrapped**, and how it diverged from a template, is
  a [record](../writing.md#record), not architecture.

### Link the other two from the opening

Each document's opening, after the sentence naming its reader and question,
links the other two for what it leaves out, by the question they answer:
`How these rules are carried out is in [internals.md](./internals.md).`

**Why:** a reader who arrived at the wrong one of three similar-sounding
documents finds the right one in the second sentence.

**Checked by:** `lint-docs` (`doc-trio`).

## `domain.md`

### Open with the problem, then the model at a glance

Lay the document out in this order:

1. **`## The Problem Space`**: the situation the project models, then the few
   consequences that shape the whole domain, one bullet each, linked to the
   section that works it out.
2. **`## The Model at a Glance`**: one Mermaid diagram of the main concepts and
   their relations, with cardinalities, then one line per concept.
3. **A lifecycle, when the concepts have one** (nbkp's `## A Run`, photree's
   `## An Album's Life`): the stages in order, each linked to its section.
4. **One `##` per concept**, then the rules that span several of them.
5. **`## Glossary`**, last.

**Why:** a newcomer needs to know why the model is shaped the way it is before
its details make sense, and the overview tells them which section to read
next. nbkp and photree arrived at this order separately.

**Checked by:** `lint-docs`.

**Not checked:** a check is not written yet: it would look for `## The Problem
Space`, then `## The Model at a Glance`, opening `domain.md`.

### Define each concept, then its relations, then its invariants

A concept's section opens with one sentence saying what it is, in terms a user
would recognize. Its relations to the other concepts follow, then the rules it
must satisfy, each under a heading of its own when other documents, or the
code's error messages, link to it (photree's
`### No Membership Cycles`).

**Why:** the invariants are what a change most often breaks, and a rule with a
heading can be linked from the check that enforces it and the error that
reports it.

**Not checked:** it takes judgement: what a concept is, and which of its rules
are invariants, is a reading of the domain.

### Name what a user sees, never what only the code sees

Write in the domain's vocabulary. Commands, configuration keys and the files a
user handles are part of it. Modules, classes and functions are not: they
belong in `architecture.md` or `internals.md`.

**Why:** `domain.md` is written for users and contributors alike, and a name
from the code is meaningless to the first and goes stale on the next refactor,
without anything failing.

**Not checked:** it takes judgement: whether a name is the domain's or only the
code's is a reading of it.

### End with a glossary every other document draws on

`## Glossary` is a two-column table, `Term | Definition`, sorted, one line per
term, covering every domain term the project's other documents use. A
`### Abbreviations in the code` table follows it when the code abbreviates
domain terms, as
[general.md](../../coding/general.md#name-from-the-domains-vocabulary-then-the-surfaces-conventions)
has it list them.

**Why:** the glossary is where
[writing.md](../writing.md#answer-one-question-with-the-reasoning-beside-it)
sends every explanation for its vocabulary. A term missing from it is defined
somewhere else, differently, or nowhere.

**Checked by:** `lint-docs` (`doc-trio`).

## `architecture.md`

### Open with the stack, then the module overview

Lay the document out in this order, each part when the project has it:

1. **What the code is built with**: the language and the frameworks that shape
   its structure, in a paragraph or a `## Built with` list.
2. **`## Module Overview`**: in a Python project, the graph
   [generated](../layout.md#generate-references-from-the-code-and-check-them) by
   `depgraph`; elsewhere, a table of the top-level folders, what each holds,
   and where it runs (alberta-hiking-resources'
   `## How the code is organised`).
3. **`### Layering`**: the dependency rules, as
   [below](#state-each-layering-rule-with-its-reason-and-leave-the-list-to-the-check).
4. **`### Package Map`**: a table, `Layer | Packages | Contents`, from the base
   up, then a bullet per package whose contents need more than a cell.
5. **`## Where New Code Goes`**: as
   [below](#say-where-each-kind-of-new-code-goes).

**Why:** a contributor navigating the code first wants the whole shape, then
the rules that keep it, then the one package they are about to change.

**Not checked:** it takes judgement: each part is there only when the project
has it, which a check of the headings cannot tell.

### State each layering rule with its reason, and leave the list to the check

Give each layering rule as a bullet: the rule in bold, then why it exists.
Name the check that enforces the rules (`mise run lint-boundaries` and the
import-linter contracts, in a Python project) and say that it, not the
document, is the source of truth. Name an exception only where the reader needs
its reason; how the contracts change is
[python.md › Change the import-linter contracts deliberately](../../coding/python.md#change-the-import-linter-contracts-deliberately-never-to-let-an-edge-through).

**Why:** the check already rejects a broken rule, so what the document adds is
the reason, which is what a contributor tempted to bend the rule needs. A
second list of the contracts drifts from them, as
[Let a check hold what a check can enforce](guidelines.md#let-a-check-hold-what-a-check-can-enforce)
argues.

**Not checked:** it takes judgement: whether each bullet gives a reason, and
whether the document copies the contracts, is a reading of it.

### Say where each kind of new code goes

List the additions the project expects (a command, a configuration field, a
source, a region) and, for each, the files it touches. Where a checklist under
`docs/guidelines/` gives every step of one, link to it instead of repeating
the steps.

**Why:** a contributor adding the hundredth command should not have to infer
from ninety-nine where it goes, and two contributors who infer differently
start a second convention.

**Not checked:** it takes judgement: which additions a project expects, and
which files each touches, is a reading of the code.

## `internals.md`

### Group it by what a change to the behavior touches

Lay the document out in this order, each part when the project has it:

1. **The guarantees every operation keeps**: how it stays consistent when a
   run fails or is killed, locking, concurrency (photree's
   `## Staying Consistent When a Run Fails`, nbkp's `### The Run Lock`).
2. **What it persists**: every file or directory it writes, as a tree, then
   each format with a real example
   ([Use real examples](../writing.md#use-real-examples)).
3. **`## Processes`**: one `###` per operation, its steps in the order they run,
   and what happens when one fails.
4. **`## External Commands`**: as
   [below](#list-every-external-command-with-its-exact-arguments).

**Why:** a change to one behavior has to respect the guarantees, read and write
the formats, and fit the process it belongs to. Grouped this way, each is one
section to find, rather than scattered through the description of every
operation.

**Not checked:** it takes judgement: which guarantees, formats and processes a
project has is a reading of its code.

### Put each decision under the behavior it explains, as `Why …`

Give each decision a `#### Why <the choice>` heading (`#### Why udisks2`),
directly under the section describing the behavior. Name the alternatives it
was chosen over, and what rules each out.

**Why:** the reasoning is found by whoever is changing the behavior, at the
moment they are about to undo it. Naming the alternatives saves the next person
from trying them again.

**Not checked:** it takes judgement: which passages are decisions, and which
alternatives were weighed, is a reading of the design.

### List every external command with its exact arguments

One table per area, `Command | Purpose`, giving each command exactly as it is
run, with placeholders for paths. Precede it with the system dependencies: what
each program is used for, and which commands need it.

**Why:** a user deciding whether to let the tool loose on their system needs to
see everything it runs, and a contributor needs the full surface before changing
how a program is called. This section is a reference held inside an explanation,
a known departure from
[Write one kind per document](../writing.md#write-one-kind-per-document): it
only makes sense beside the behavior it serves.

**Not checked:** a check is not written yet: it would compare the programs the
code runs with those in the `## External Commands` tables.
